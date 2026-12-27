/**
 * Sidebar Component
 *
 * VSCode-style Explorer sidebar. Renders a collapsible hierarchical tree:
 *   Source Files  → expandable containers (default collapsed)
 *     Symbols     → expandable when something is declared inside them
 *
 * No physical directories are shown — files are the outermost level.
 * Also hosts: Search input + Language/Type Filter popover at the top.
 */
import React, { useState, useMemo } from 'react';
import { groupByParent, visibleChildren } from './graphData';
import { LANGUAGES, NODE_TYPES, extensionOf, isSymbol } from './nodeTypes';

// ---------------------------------------------------------------------------
// Tree building: files as outermost level, no directory grouping
// ---------------------------------------------------------------------------
const byLabel = (a, b) => a.label.localeCompare(b.label);
const matches = (node, query) => node.label.toLowerCase().includes(query);

/** A search keeps matching nodes, and the nodes that lead to them. */
function treeMatchesSearch(node, childrenOf, query) {
  return !query || matches(node, query)
    || (childrenOf.get(node.id) || []).some(c => treeMatchesSearch(c, childrenOf, query));
}

// ---------------------------------------------------------------------------
// SVG icon components
// ---------------------------------------------------------------------------
function ChevronRight({ size = 12 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 12 12" style={{ display: 'block', flexShrink: 0 }}>
      <path d="M4.5 2.5l4 3.5-4 3.5" stroke="currentColor" strokeWidth="1.2" fill="none" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function ChevronDown({ size = 12 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 12 12" style={{ display: 'block', flexShrink: 0 }}>
      <path d="M2.5 4.5l3.5 4 3.5-4" stroke="currentColor" strokeWidth="1.2" fill="none" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function FileIcon({ ext }) {
  const color = LANGUAGES[ext]?.color || '#858585';
  return (
    <svg width="13" height="14" viewBox="0 0 13 16" fill="none" style={{ flexShrink: 0 }}>
      <path d="M1 1.5A.5.5 0 0 1 1.5 1H8L12 5V14.5a.5.5 0 0 1-.5.5h-10a.5.5 0 0 1-.5-.5v-13Z" fill={color} opacity="0.9" />
      <path d="M8 1l4 4H8V1Z" fill={color} opacity="0.5" />
    </svg>
  );
}

function ClassIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 14 14" fill="none" style={{ flexShrink: 0 }}>
      <rect x="1" y="2" width="12" height="10" rx="1" stroke={NODE_TYPES.class.color} strokeWidth="1.3" fill="none" />
      <line x1="1" y1="6" x2="13" y2="6" stroke={NODE_TYPES.class.color} strokeWidth="1" />
    </svg>
  );
}

function SymbolIcon({ type }) {
  const color = NODE_TYPES[type]?.color || '#858585';
  return (
    <svg width="14" height="14" viewBox="0 0 14 14" fill="none" style={{ flexShrink: 0 }}>
      <circle cx="7" cy="7" r="3.5" stroke={color} strokeWidth="1.3" fill="none" />
      <circle cx="7" cy="7" r="1.2" fill={color} />
    </svg>
  );
}

function ExplorerIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round">
      <path d="M3 7h4l2-3h12" /><rect x="3" y="7" width="18" height="13" rx="1" />
    </svg>
  );
}

// ---------------------------------------------------------------------------
// Tree item renderer
// ---------------------------------------------------------------------------
function TreeItem({ node, depth, ...shared }) {
  const { childrenOf, hiddenTypes, search, selectedNodeId, onNodeSelect } = shared;
  // All items start collapsed
  const [expanded, setExpanded] = useState(false);

  const isFile = node.type === 'file';
  const children = visibleChildren(node.id, childrenOf, hiddenTypes);
  const shownChildren = children
    .filter(c => treeMatchesSearch(c, childrenOf, search))
    .sort((a, b) => (b.type === 'class') - (a.type === 'class') || byLabel(a, b));
  if (search && !matches(node, search) && shownChildren.length === 0) return null;

  const isSelected = selectedNodeId === node.id;
  const color = isFile ? undefined : NODE_TYPES[node.type]?.color;

  return (
    <div>
      <div
        className={`tree-row${isFile ? ' tree-row--file' : ''}${isSelected ? ' tree-row--active' : ''}`}
        style={{ paddingLeft: 8 + depth * 12 }}
        onClick={() => {
          if (isSelected && expanded) {
            // Second click: collapse and deselect
            setExpanded(false);
            onNodeSelect(null);
          } else {
            if (children.length > 0) setExpanded(e => !e);
            onNodeSelect(node);
          }
        }}
      >
        <span className="tree-chevron">
          {children.length > 0 && (expanded ? <ChevronDown /> : <ChevronRight />)}
        </span>
        <span className="tree-icon">
          {isFile ? <FileIcon ext={extensionOf(node.label)} />
            : node.type === 'class' ? <ClassIcon /> : <SymbolIcon type={node.type} />}
        </span>
        <span className="tree-label" style={{ color }}>{node.label}</span>
        {children.length > 0 && !expanded && <span className="tree-badge">{children.length}</span>}
      </div>
      {expanded && shownChildren.map(child => (
        <TreeItem key={child.id} node={child} depth={depth + 1} {...shared} />
      ))}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Main Sidebar
// ---------------------------------------------------------------------------
function toggled(set, value) {
  const next = new Set(set);
  if (!next.delete(value)) next.add(value);
  return next;
}

export default function Sidebar({
  nodes, selectedNodeId, onNodeSelect, workspaceName, collapsed, onToggleCollapse, width,
  hiddenLangs, onHiddenLangsChange, hiddenTypes, onHiddenTypesChange,
  showRelationships, onShowRelationshipsChange,
}) {
  const [search, setSearch] = useState('');
  const [showFilter, setShowFilter] = useState(false);

  const childrenOf = useMemo(() => groupByParent(nodes), [nodes]);
  const files = useMemo(() => nodes.filter(n => n.type === 'file').sort(byLabel), [nodes]);
  const presentLangs = useMemo(() => {
    const exts = new Set(files.map(f => extensionOf(f.label)));
    return Object.keys(LANGUAGES).filter(ext => exts.has(ext));
  }, [files]);
  const presentTypes = useMemo(() => {
    const types = new Set(nodes.filter(isSymbol).map(n => n.type));
    return Object.keys(NODE_TYPES).filter(type => types.has(type));
  }, [nodes]);

  const hiddenCount = presentLangs.filter(l => hiddenLangs.has(l)).length
    + presentTypes.filter(t => hiddenTypes.has(t)).length
    + (showRelationships ? 0 : 1);

  // --- Collapsed state: render slim icon strip ---
  if (collapsed) {
    return (
      <div className="sidebar sidebar--collapsed">
        <button
          className="sidebar-collapse-btn sidebar-collapse-btn--expand"
          onClick={onToggleCollapse}
          title="Show Explorer"
        >
          <ExplorerIcon />
        </button>
      </div>
    );
  }

  return (
    <div className="sidebar" style={width ? { width, minWidth: width, maxWidth: width, position: 'relative' } : { position: 'relative' }}>
      {/* Header row: EXPLORER title + collapse button */}
      <div className="sidebar-explorer-header">
        <span className="sidebar-explorer-title">EXPLORER</span>
        <button
          className="sidebar-collapse-btn"
          onClick={onToggleCollapse}
          title="Collapse Explorer"
        >
          {/* «  chevrons-left */}
          <svg width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round">
            <path d="M9 3L5 7l4 4M5 3l-4 4 4 4" />
          </svg>
        </button>
      </div>

      {/* Workspace root label */}
      {workspaceName && (
        <div className="sidebar-workspace-row">
          <ChevronDown size={11} />
          <span className="sidebar-workspace-name">{workspaceName.toUpperCase()}</span>
        </div>
      )}

      {/* Search + Filter row */}
      <div className="sidebar-search-row">
        <div className="sidebar-search-container">
          <svg className="sidebar-search-icon" width="12" height="12" viewBox="0 0 16 16" fill="currentColor">
            <path d="M11.742 10.344a6.5 6.5 0 1 0-1.397 1.398h-.001c.03.04.062.078.098.115l3.85 3.85a1 1 0 0 0 1.415-1.414l-3.85-3.85a1.007 1.007 0 0 0-.115-.099zm-5.242 1.656a5.5 5.5 0 1 1 0-11 5.5 5.5 0 0 1 0 11z" />
          </svg>
          <input
            className="sidebar-search-input"
            placeholder="Search"
            value={search}
            onChange={e => setSearch(e.target.value)}
            id="sidebar-search"
          />
        </div>
        <button
          className={`sidebar-filter-btn${showFilter ? ' sidebar-filter-btn--active' : ''}${hiddenCount > 0 ? ' sidebar-filter-btn--dirty' : ''}`}
          onClick={() => setShowFilter(f => !f)}
          title="Filter"
          id="sidebar-filter-toggle"
        >
          <svg width="13" height="13" viewBox="0 0 16 16" fill="currentColor">
            <path d="M6 10.5a.5.5 0 0 1 .5-.5h3a.5.5 0 0 1 0 1h-3a.5.5 0 0 1-.5-.5zm-2-3a.5.5 0 0 1 .5-.5h7a.5.5 0 0 1 0 1h-7a.5.5 0 0 1-.5-.5zm-2-3a.5.5 0 0 1 .5-.5h11a.5.5 0 0 1 0 1h-11a.5.5 0 0 1-.5-.5z" />
          </svg>
          {hiddenCount > 0 && (
            <span className="sidebar-filter-badge">{hiddenCount}</span>
          )}
        </button>
      </div>

      {/* Filter popover */}
      {showFilter && (
        <div className="sidebar-filter-panel">
          {presentLangs.length > 0 && (
            <div className="sidebar-filter-section">
              <div className="sidebar-filter-section-title">LANGUAGES</div>
              {presentLangs.map(lang => (
                <label key={lang} className="sidebar-filter-item">
                  <input type="checkbox" checked={!hiddenLangs.has(lang)} onChange={() => onHiddenLangsChange(toggled(hiddenLangs, lang))} />
                  <span className="sidebar-filter-dot" style={{ background: LANGUAGES[lang].color }} />
                  <span>{lang.toUpperCase()}</span>
                </label>
              ))}
            </div>
          )}
          <div className="sidebar-filter-section">
            <div className="sidebar-filter-section-title">SYMBOL TYPES</div>
            {presentTypes.map(type => (
              <label key={type} className="sidebar-filter-item">
                <input type="checkbox" checked={!hiddenTypes.has(type)} onChange={() => onHiddenTypesChange(toggled(hiddenTypes, type))} />
                <span className="sidebar-filter-dot" style={{ background: NODE_TYPES[type].color }} />
                <span>{NODE_TYPES[type].label}</span>
              </label>
            ))}
          </div>
          <div className="sidebar-filter-section">
            <div className="sidebar-filter-section-title">LINES</div>
            <label className="sidebar-filter-item" title="Green lines between things that call or use each other">
              <input type="checkbox" checked={showRelationships} onChange={() => onShowRelationshipsChange(!showRelationships)} />
              <span className="sidebar-filter-dot" style={{ background: '#a3ff5c' }} />
              <span>RELATIONSHIPS</span>
            </label>
          </div>
        </div>
      )}

      {/* Tree */}
      <div className="sidebar-tree" id="sidebar-tree">
        {files.length === 0 && (
          <div className="sidebar-empty">No symbols found.</div>
        )}
        {files.filter(f => !hiddenLangs.has(extensionOf(f.label))).map(file => (
          <TreeItem
            key={file.id} node={file} depth={0}
            childrenOf={childrenOf} hiddenTypes={hiddenTypes} search={search.trim().toLowerCase()}
            selectedNodeId={selectedNodeId} onNodeSelect={onNodeSelect}
          />
        ))}
      </div>
    </div>
  );
}
