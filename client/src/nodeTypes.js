/**
 * Every kind of node Loom draws, and its colour. The graph, the sidebar and
 * the SVG export all read from here.
 *
 * Symbol colours were picked to stay apart from each other and from the
 * selected, root and cycle colours.
 */
export const NODE_TYPES = {
  class:     { label: 'CLASSES',    color: '#4EC9B0' },
  interface: { label: 'CONTRACTS',  color: '#C792EA' },
  struct:    { label: 'STRUCTS',    color: '#56B6C2' },
  enum:      { label: 'ENUMS',      color: '#F98C1F' },
  type:      { label: 'TYPES',      color: '#5B6CF9' },
  extension: { label: 'EXTENSIONS', color: '#FA429E' },
  module:    { label: 'MODULES',    color: '#E5C07B' },
  component: { label: 'COMPONENTS', color: '#F9D51F' },
  function:  { label: 'FUNCTIONS',  color: '#DCDCAA' },
  method:    { label: 'METHODS',    color: '#559EE7' },
  macro:     { label: 'MACROS',     color: '#F91FF9' },
  constant:  { label: 'CONSTANTS',  color: '#FDB9D0' },
  property:  { label: 'PROPERTIES', color: '#C3D9F7' },
};

/** Off until asked for: these can outnumber everything else. */
export const HIDDEN_BY_DEFAULT = ['constant', 'property'];

const CALLABLE = new Set(['function', 'method', 'component', 'class', 'struct', 'enum', 'macro']);

/** True for code symbols, false for files and the root. */
export const isSymbol = (node) => !!node && node.type in NODE_TYPES;

/** True for nodes that can have a call graph. */
export const isCallable = (node) => !!node && CALLABLE.has(node.type);

export const LANGUAGES = {
  // Web / JS ecosystem
  py:    { label: 'PYTHON',     color: '#c2c2c2' },
  js:    { label: 'JS',         color: '#f7df1e' },
  jsx:   { label: 'REACT',      color: '#61dafb' },
  ts:    { label: 'TS',         color: '#007acc' },
  tsx:   { label: 'TS-REACT',   color: '#3178c6' },
  // Systems languages
  c:     { label: 'C',          color: '#a8b9cc' },
  h:     { label: 'C HEADER',   color: '#a8b9cc' },
  cpp:   { label: 'C++',        color: '#f34b7d' },
  hpp:   { label: 'C++ HEADER', color: '#f34b7d' },
  java:  { label: 'JAVA',       color: '#b07219' },
  cs:    { label: 'C#',         color: '#178600' },
  rs:    { label: 'RUST',       color: '#dea584' },
  go:    { label: 'GO',         color: '#00ADD8' },
  // JVM / FP
  scala: { label: 'SCALA',      color: '#DC322F' },
  kt:    { label: 'KOTLIN',     color: '#7F52FF' },
  kts:   { label: 'KOTLIN SCR', color: '#7F52FF' },
  // Scripting
  rb:    { label: 'RUBY',       color: '#CC342D' },
  php:   { label: 'PHP',        color: '#777BB4' },
  lua:   { label: 'LUA',        color: '#2C7EDE' },  // official navy is too dark here
  pl:    { label: 'PERL',       color: '#0298C3' },
  pm:    { label: 'PERL MOD',   color: '#0298C3' },
  r:     { label: 'R',          color: '#276DC3' },
  sh:    { label: 'SHELL',      color: '#89E051' },
  bash:  { label: 'BASH',       color: '#89E051' },
  // Mobile / modern
  swift: { label: 'SWIFT',      color: '#F05138' },
  dart:  { label: 'DART',       color: '#00B4AB' },
  // Functional / emerging
  ex:    { label: 'ELIXIR',     color: '#6E4A7E' },
  exs:   { label: 'ELIXIR SCR', color: '#6E4A7E' },
  zig:   { label: 'ZIG',        color: '#F7A41D' },
  // Notebooks
  ipynb: { label: 'JUPYTER',    color: '#F37726' },
};

export const extensionOf = (name) => name.split('.').pop().toLowerCase();

const SYNTAX = {
  py: 'python', ipynb: 'python',
  js: 'javascript', jsx: 'javascript', ts: 'typescript', tsx: 'typescript',
  c: 'c', h: 'c', cpp: 'cpp', hpp: 'cpp',
  java: 'java', cs: 'csharp', rs: 'rust', go: 'go',
  scala: 'scala', kt: 'kotlin', kts: 'kotlin',
  rb: 'ruby', php: 'php', lua: 'lua', pl: 'perl', pm: 'perl', r: 'r',
  sh: 'shell', bash: 'shell', swift: 'swift', dart: 'dart',
  ex: 'elixir', exs: 'elixir', zig: 'zig',
};

/** Name of a file's language in the source viewer and in Markdown, if known. */
export const syntaxOf = (name) => SYNTAX[extensionOf(name)];

/** The color of a node in the main graph. The selected one stands out. */
export function nodeColorOf(node, selected) {
  if (selected?.id === node.id) return "#00ff88";
  if (node.type === "root") return "#ff0000";
  if (node.type === "file") {
    return LANGUAGES[extensionOf(node.label)]?.color || "#ffffff";
  }
  return NODE_TYPES[node.type]?.color || "#888888";
}
