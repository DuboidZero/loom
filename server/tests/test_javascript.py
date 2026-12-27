def test_classes_and_same_names(parse):
    p = parse(a_js="""
class A { save() { this.check(); } check() {} static make() {} #size = 1; go = () => { this.save(); } }
class B { save() { this.check(); } check() { helper(); } get x() { return 1; } }
function helper() {}
A.prototype.late = function () { this.save(); };
function run() { new A(); A.make(); B.make(); }
""")
    assert p.tree == {
        "class:A": "a.js", "method:A.save": "class:A", "method:A.check": "class:A",
        "method:A.make": "class:A", "property:A.#size": "class:A", "method:A.go": "class:A",
        "method:A.late": "class:A",
        "class:B": "a.js", "method:B.save": "class:B", "method:B.check": "class:B", "method:B.x": "class:B",
        "function:helper": "a.js", "function:run": "a.js",
    }
    assert p.tags("method:B.x") == ["getter"]
    assert p.tags("method:A.make") == ["static"]
    assert p.calls() == {
        ("method:A.save", "method:A.check"), ("method:B.save", "method:B.check"),
        ("method:B.check", "function:helper"), ("method:A.go", "method:A.save"),
        ("method:A.late", "method:A.save"),
        ("function:run", "class:A"), ("function:run", "method:A.make"),
    }


def test_react(parse):
    p = parse(a_jsx="""
const API = "x";
export default function App() {
  const load = useCallback(async () => { fetch(API); }, []);
  const onClick = () => load();
  const local = 5;
  const data = useThing();
  return <Row onClick={onClick}><p>{local}</p></Row>;
}
const Row = memo(({ onClick }) => <div onClick={onClick} />);
function useThing() { return 1; }
class Old extends React.Component { render() { return <Row />; } }
const Upper = () => 1;
""")
    assert p.tree == {
        "constant:API": "a.jsx",
        "component:App": "a.jsx", "function:App.load": "component:App", "function:App.onClick": "component:App",
        "component:Row": "a.jsx", "function:useThing": "a.jsx",
        "component:Old": "a.jsx", "method:Old.render": "component:Old",
        "function:Upper": "a.jsx",
    }
    assert p.tags("function:useThing") == ["hook"]
    assert p.calls() == {
        ("component:App", "function:useThing"), ("component:App", "component:Row"),
        ("component:App", "function:App.onClick"), ("function:App.onClick", "function:App.load"),
        ("method:Old.render", "component:Row"),
    }


def test_objects_and_exports(parse):
    p = parse(a_js="""
const fs = require("fs");
let count = 0;
const api = { load() { helper(); }, save: async () => {}, n: 1 };
module.exports = { run: function () {} };
exports.foo = function () {};
function helper() { const inner = { skip() {} }; el.onclick = () => {}; }
// function commented() {}
const s = "function quoted() {}";
""")
    assert p.tree == {
        "constant:api": "a.js", "method:api.load": "constant:api", "method:api.save": "constant:api",
        "function:run": "a.js", "function:foo": "a.js", "function:helper": "a.js", "constant:s": "a.js",
    }
    assert p.calls() == {("method:api.load", "function:helper")}


def test_typescript(parse):
    p = parse(a_ts="""
@Injectable()
export class A { constructor(private db: Db, plain: string) {} abstract q(): void; @Get("x") list() { this.db.find(); } }
export enum Color { Red }
type Shape = { a: string };
interface I { m(): void }
namespace N { export function f() {} }
declare function g(): void;
export default () => 1;
""")
    assert p.tree == {
        "class:A": "a.ts", "method:A.constructor": "class:A", "property:A.db": "class:A", "method:A.list": "class:A",
        "enum:Color": "a.ts", "type:Shape": "a.ts", "interface:I": "a.ts",
        "module:N": "a.ts", "function:N.f": "module:N", "function:default": "a.ts",
    }
    assert p.tags("method:A.list") == ["@Get"]
    assert p.tags("method:A.constructor") == ["constructor"]


def test_calls_across_files(parse):
    p = parse(
        a_tsx="export const A = () => <B run={() => api.load()} />;",
        b_jsx="export function B() { return <i/>; }",
        api_js="export function load() {}",
        c_py="def load(): pass",
    )
    assert p.calls() == {("component:A", "component:B"), ("component:A", "function:load")}
