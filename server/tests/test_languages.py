"""One sample per tree-sitter language: every kind it captures, and its calls."""
import pytest

from parsing.languages import LANGUAGES
from parsing.treesitter import supports

CASES = {}


def case(ext, source, tree, calls=(), tags=None):
    """`tree` is indented text; a child is indented below its parent."""
    parents, expected = [], {}
    for line in tree.strip("\n").splitlines():
        depth = (len(line) - len(line.lstrip())) // 2
        parents[depth:] = [line.strip()]
        expected[line.strip()] = parents[depth - 1] if depth else f"a.{ext}"
    CASES[ext] = (source, expected, {tuple(c.split(" -> ")) for c in calls}, tags or {})


case("java", """
@Entity public class A<T> extends B {
  private static final int MAX = 1; int a, b;
  A(int x) { this.save(); }
  @Override public void save() { new P(1); E.go(); foo(); list.forEach(this::foo); }
  void foo() { String s = "save()"; /* save() */ }
}
enum E { X; static void go() {} }
record P(int x) {}
interface I { int Q = 1; void q(); default void d() {} }
""", """
class:A
  constant:A.MAX
  property:A.a
  property:A.b
  method:A.A
  method:A.save
  method:A.foo
enum:E
  method:E.go
class:P
interface:I
  constant:I.Q
  method:I.d
""", ["method:A.A -> method:A.save", "method:A.save -> class:P", "method:A.save -> method:E.go",
      "method:A.save -> method:A.foo"],
     {"class:P": ["record"], "method:A.A": ["constructor"], "method:A.save": ["@Override"]})

case("cs", """
namespace N.M {
  [Serializable] public class A : B {
    const int Max = 1; private int _x;
    public int X { get { return Count(); } }
    public A() {}
    public void Save() { this.Count(); Util.Go(); new S(); void Local() {} Local(); }
    int Count() => 1;
  }
  static class Util { public static void Go() {} }
  struct S {} record R(int Y); enum E { A } delegate void D();
  interface I { void M(); }
}
""", """
class:A
  constant:A.Max
  property:A._x
  property:A.X
  method:A.A
  method:A.Save
    function:A.Save.Local
  method:A.Count
class:Util
  method:Util.Go
struct:S
class:R
enum:E
type:D
interface:I
""", ["property:A.X -> method:A.Count", "method:A.Save -> method:A.Count", "method:A.Save -> method:Util.Go",
      "method:A.Save -> struct:S", "method:A.Save -> function:A.Save.Local"],
     {"class:A": ["[Serializable]"], "class:R": ["record"]})

case("c", """
#ifndef A_H
#define A_H
#define MAX 10
#define SQ(x) ((x)*(x))
struct Fwd;
typedef struct { int x; } Point;
typedef struct Node { int y; } Node;
union U { int a; };
enum Color { RED };
typedef int (*cb)(int);
static const int LIMIT = 3;
int prototype(int a);
static int *helper(struct Node *n) { const int local = SQ(2); return 0; }
int main(void) { helper(0); run(&helper); return 0; } // prototype()
#endif
""", """
macro:MAX
macro:SQ
struct:Point
struct:Node
struct:U
enum:Color
type:cb
constant:LIMIT
function:helper
function:main
""", ["function:helper -> macro:SQ", "function:main -> function:helper"], {"struct:U": ["union"]})

case("cpp", """
namespace ns {
class A : B { public:
  int size;
  A() {} ~A() {}
  void save() { check(); this->check(); Util::go(); new P(); }
  void check() const {}
  void late();
  static const int K = 1;
};
struct P { int q; };
struct Util { static void go() {} };
}
void ns::A::late() { save(); }
template <typename T> T tmpl(T a) { return a; }
enum class E { X }; using Str = int; constexpr int LIMIT = 3;
A operator+(A a, A b) { return tmpl<int>(a); }
""", """
module:ns
  class:ns.A
    method:ns.A.A
    method:ns.A.~A
    method:ns.A.save
    method:ns.A.check
    method:ns.A.late
    constant:ns.A.K
  struct:ns.P
  struct:ns.Util
    method:ns.Util.go
function:tmpl
enum:E
type:Str
constant:LIMIT
function:operator+
""", ["method:ns.A.save -> method:ns.A.check", "method:ns.A.save -> method:ns.Util.go",
      "method:ns.A.save -> struct:ns.P", "method:ns.A.late -> method:ns.A.save",
      "function:operator+ -> function:tmpl"],
     {"function:tmpl": ["template"], "method:ns.A.~A": ["destructor"]})

case("go", """
package a
const Max = 1
const ( _ = iota; Two )
func (t *T) Save() { t.check(); helper(); f := func() { const x = 1 }; f(); _ = U{} }
type T struct { a int }
type U struct {}
func (u U) check() {}
func (t T) check() {}
type I interface { M() }
type Num int
type Str = string
func helper() {}
""", """
constant:Max
constant:Two
struct:T
  method:T.Save
  method:T.check
struct:U
  method:U.check
interface:I
type:Num
type:Str
function:helper
""", ["method:T.Save -> method:T.check", "method:T.Save -> function:helper", "method:T.Save -> struct:U"])

case("rs", """
#[derive(Debug)] pub struct A { x: i32 }
enum E { X } union U { a: i32 } type S = i32; const MAX: i32 = 1; static G: i32 = 2;
trait T { fn q(&self); fn d(&self) {} }
impl A { pub fn new() -> Self { A { x: 1 } } fn save(&self) { self.check(); Self::new(); mac!(); println!("{}", total(1)); } }
impl T for A { fn check(&self) {} }
impl E { fn check(&self) {} }
mod m { fn inner() {} }
mod elsewhere;
macro_rules! mac { () => {} }
fn total(x: i32) -> i32 { const L: i32 = 1; x }
""", """
struct:A
  method:A.new
  method:A.save
  method:A.check
enum:E
  method:E.check
struct:U
type:S
constant:MAX
constant:G
interface:T
  method:T.d
module:m
  function:m.inner
macro:mac
function:total
""", ["method:A.new -> struct:A", "method:A.save -> method:A.check", "method:A.save -> method:A.new",
      "method:A.save -> macro:mac", "method:A.save -> function:total"],
     {"struct:A": ["#[derive]"], "struct:U": ["union"]})

case("rb", """
module M
  MAX = 1
  class A < B
    attr_accessor :x, :y
    before_action :check
    def initialize; end
    def save(a) = check
    def check; self.valid?; end
    def valid?; C.new; end
    def self.make; end
  end
  class C; def check; end; end
end
def helper; M::A.make; end
""", """
module:M
  constant:M.MAX
  class:M.A
    property:M.A.x
    property:M.A.y
    method:M.A.initialize
    method:M.A.save
    method:M.A.check
    method:M.A.valid?
    method:M.A.make
  class:M.C
    method:M.C.check
function:helper
""", ["class:M.A -> method:M.A.check", "method:M.A.save -> method:M.A.check", "method:M.A.check -> method:M.A.valid?",
      "method:M.A.valid? -> class:M.C", "function:helper -> method:M.A.make"],
     {"method:M.A.make": ["static"]})

case("php", """<?php
namespace App;
const TOP = 1;
#[Attr] abstract class A extends B {
  const MAX = 1; private static int $x = 1; public $y;
  public function __construct(private Db $db) {}
  public static function save() { $this->check(); self::go(); C::go(); new C(); helper(); }
  function check() {} static function go() {} abstract function q();
}
class C { static function go() {} function check() {} }
trait T { function t() {} }
interface I { function m(); }
enum E: string { case X = 'x'; function f() {} }
function helper() { $f = function() {}; }
""", """
constant:TOP
class:A
  constant:A.MAX
  property:A.x
  property:A.y
  method:A.__construct
  property:A.db
  method:A.save
  method:A.check
  method:A.go
class:C
  method:C.go
  method:C.check
interface:T
  method:T.t
interface:I
enum:E
  method:E.f
function:helper
""", ["method:A.save -> method:A.check", "method:A.save -> method:A.go", "method:A.save -> method:C.go",
      "method:A.save -> class:C", "method:A.save -> function:helper"], {"interface:T": ["trait"]})

case("swift", """
typealias Str = String
let maxSize = 3
class A: B {
  var x: Int = 1
  static let shared = A()
  var y: Int { return go() }
  init() {}
  func save() { self.go(); helper(); S() }
  @IBAction func go() {}
}
struct S { let a: Int }
enum E { case x; func f() {} }
protocol P { func q() }
extension A { func ext() { save() } }
actor Act {}
func helper() { let local = 2 }
""", """
type:Str
constant:maxSize
class:A
  property:A.x
  constant:A.shared
  property:A.y
  method:A.init
  method:A.save
  method:A.go
struct:S
  property:S.a
enum:E
  method:E.f
interface:P
extension:A
  method:A.ext
class:Act
function:helper
""", ["property:A.y -> method:A.go", "method:A.save -> method:A.go", "method:A.save -> function:helper",
      "method:A.save -> struct:S", "method:A.ext -> method:A.save"],
     {"method:A.go": ["@IBAction"], "class:Act": ["actor"]})

case("kt", """
const val MAX = 1
typealias Str = String
@Entity
data class A(val x: Int, y: Int) : B() {
    private var z = 1
    val w: Int
        get() = calc()
    constructor() : this(1, 2)
    fun calc(): Int { return 1 }
    fun save() {
        this.calc()
        list.map { helper() }
        O.f()
        run(::helper)
    }
    companion object {
        fun make() {}
    }
}
object O {
    fun f() {}
}
enum class E {
    X;
    fun g() {}
}
interface I {
    fun q()
    fun d() {}
}
fun String.ext() = 1
fun helper() {
    val local = 2
}
""", """
constant:MAX
type:Str
class:A
  property:A.x
  property:A.z
  property:A.w
  method:A.constructor
  method:A.calc
  method:A.save
  method:A.make
module:O
  function:O.f
enum:E
  method:E.g
interface:I
  method:I.d
function:ext
function:helper
""", ["property:A.w -> method:A.calc", "method:A.save -> method:A.calc", "method:A.save -> function:helper",
      "method:A.save -> function:O.f"], {"class:A": ["@Entity", "data"], "function:ext": ["extension"]})

case("dart", """
const max = 1;
typedef Cb = void Function();
class A extends B {
  final int x = 1; static const K = 2;
  A(this.x);
  factory A.make() => A(1);
  void save() { this.check(); helper(); U.go(); const local = 1; }
  // between signature and body
  int get check => 1;
  static void st() {}
  void abs();
}
class U { static void go() {} }
enum E { x }
mixin M { void m() {} }
extension Ext on A { void e() {} }
void helper() { var f = () { max; }; }
""", """
constant:max
type:Cb
class:A
  property:A.x
  constant:A.K
  method:A.make
  method:A.save
  method:A.check
  method:A.st
class:U
  method:U.go
enum:E
interface:M
  method:M.m
extension:Ext
  method:Ext.e
function:helper
""", ["method:A.make -> class:A", "method:A.save -> method:A.check", "method:A.save -> function:helper",
      "method:A.save -> method:U.go"], {"interface:M": ["mixin"], "method:A.st": ["static"]})


@pytest.mark.parametrize("ext", sorted(CASES))
def test_language(parse, ext):
    source, tree, calls, tags = CASES[ext]
    parsed = parse(**{f"a_{ext}": source})
    assert parsed.tree == tree
    assert parsed.calls() == calls
    for symbol, expected in tags.items():
        assert parsed.tags(symbol) == expected


@pytest.mark.parametrize("ext", sorted(LANGUAGES))
def test_grammar_loads(ext):
    assert supports(ext)


def test_methods_defined_away_from_their_header(parse):
    p = parse(a_h="class A { public: void save(); void check() {} };", a_cpp='#include "a.h"\nvoid A::save() { check(); }')
    assert p.calls() == {("method:A.save", "method:A.check")}


def test_deeply_nested_code_does_not_overflow(parse):
    p = parse(a_js="function f() { return " + "(" * 3000 + "1" + ")" * 3000 + "; }")
    assert set(p.tree) == {"function:f"}
