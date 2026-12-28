import React, { Suspense, useMemo, useState, useEffect, useRef, useCallback, useLayoutEffect } from "react";
import { Canvas, useThree } from "@react-three/fiber";
import { CameraControls, PerspectiveCamera, Line, Float, ContactShadows, Billboard, Html } from "@react-three/drei";
import { invoke } from "@tauri-apps/api/core";
import { save, open as openDialog } from "@tauri-apps/plugin-dialog";
import { writeTextFile } from "@tauri-apps/plugin-fs";
import { API } from './api';
import { applyFilters, DEFAULT_FILTER_STATE } from "./filters";
import { createLayout, layoutCallGraph, uniqueNodes } from "./graphData";
import { HIDDEN_BY_DEFAULT, isCallable, isSymbol, nodeColorOf, syntaxOf } from "./nodeTypes";
import OllamaInstaller, { checkOllamaInstalled } from './OllamaInstaller';
import OllamaNotice from './OllamaNotice';
import { prepareGit } from './prepareGit';
import { UpdateButton, UpdateSettings, useUpdates } from './Updates';
import WelcomeScreen, { saveRecentWorkspace } from './WelcomeScreen';
import Label from './Label';
import LargeGraph from './LargeGraph';
import Sidebar from './Sidebar';
import ReactMarkdown from 'react-markdown';
import logo from './logo.png';
import BottomDock, { leftOutNote } from './BottomDock';

const LAST_WORKSPACE_KEY = 'loom_last_workspace';
const OLLAMA_OFFLINE = 'Ollama is not running'; // how the backend says so
const MODEL_MISSING = /model .*not found/i;      // and how Ollama does
const NOTHING_SKIPPED = { count: 0, paths: [] };
const CALL_PANEL_WIDTH = 'min(400px, 50%)';

/** True for a github.com address, with or without `https://` in front. */
function isGithubRepositoryUrl(value) {
  const raw = (value || '').trim();
  if (!raw) return false;
  const withScheme = /^https?:\/\//i.test(raw) ? raw : `https://${raw}`;
  try {
    const parsed = new URL(withScheme);
    const host = parsed.hostname.toLowerCase();
    return host === 'github.com' || host === 'www.github.com';
  } catch {
    return false;
  }
}

/** Makes a name such as `operator<` safe to put in an SVG file. */
function escapeXml(text) {
  return text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

/** The menu bar along the top, with the dialog for cloning from GitHub. */
function TopMenuBar({
  updates,
  hasWorkspace, workspaceName,
  onOpenFolder, onOpenGithub, onCloseWorkspace,
  view, callPerspective, setCallPerspective,
  filterState, setFilterState,
  onExportJSON, onExportSVG,
  onOpenSettings, onOpenAbout,
  nodes, selectedNodes,
  loading,
  openMenu, setOpenMenu,
}) {
  const [githubModalOpen, setGithubModalOpen] = useState(false);
  const [githubUrlInput, setGithubUrlInput] = useState('');

  const closeAll = useCallback(() => setOpenMenu(null), [setOpenMenu]);

  const handleGithubSubmit = () => {
    if (!githubUrlInput.trim()) return;
    onOpenGithub(githubUrlInput.trim());
    setGithubModalOpen(false);
    setGithubUrlInput('');
    closeAll();
  };

  useEffect(() => {
    const handler = () => closeAll();
    if (openMenu) {
      document.addEventListener('click', handler);
      return () => document.removeEventListener('click', handler);
    }
  }, [openMenu, closeAll]);

  // Before the other shortcuts, so that Escape closes this and nothing else
  useEffect(() => {
    if (!githubModalOpen) return;
    const handler = (e) => {
      if (e.key !== 'Escape') return;
      e.stopPropagation();
      setGithubModalOpen(false);
    };
    window.addEventListener('keydown', handler, true);
    return () => window.removeEventListener('keydown', handler, true);
  }, [githubModalOpen]);

  return (
    <>
      <nav className="top-menubar" onClick={e => e.stopPropagation()}>
        <div className="top-menubar__brand" onClick={() => setOpenMenu(null)}>
          <img src={logo} alt="" className="top-menubar__logo" />
          <span className="top-menubar__title">LOOM</span>
        </div>

        <div className="top-menubar__item">
          <button
            className={`top-menubar__btn${openMenu === 'workspace' ? ' top-menubar__btn--open' : ''}`}
            onClick={e => { e.stopPropagation(); setOpenMenu(openMenu === 'workspace' ? null : 'workspace'); }}
            id="menu-workspace"
          >
            File
          </button>
          {openMenu === 'workspace' && (
            <div className="top-menubar__dropdown">
              <div className="top-menubar__menu-item" onClick={() => { onOpenFolder(); closeAll(); }}>
                📂 Open Folder...
              </div>
              <div className="top-menubar__menu-item" onClick={() => { closeAll(); setGithubModalOpen(true); }}>
                ⎇ Clone GitHub Repository...
              </div>
              {hasWorkspace && (
                <>
                  <div className="top-menubar__menu-sep" />
                  <div className="top-menubar__menu-item top-menubar__menu-item--danger" onClick={() => { onCloseWorkspace(); closeAll(); }}>
                    ✕ Close Workspace
                  </div>
                </>
              )}
            </div>
          )}
        </div>

        {hasWorkspace && nodes.length > 0 && (
          <div className="top-menubar__item">
            <button
              className={`top-menubar__btn${openMenu === 'view' ? ' top-menubar__btn--open' : ''}`}
              onClick={e => { e.stopPropagation(); setOpenMenu(openMenu === 'view' ? null : 'view'); }}
              id="menu-view"
            >
              View
            </button>
            {openMenu === 'view' && (
              <div className="top-menubar__dropdown">
                <div className="top-menubar__menu-section">Graph Perspective</div>
                <div
                  className={`top-menubar__menu-item${callPerspective === 'forward' ? ' top-menubar__menu-item--active' : ''}`}
                  onClick={() => { setCallPerspective('forward'); closeAll(); }}
                >
                  {callPerspective === 'forward' ? '✔ ' : '  '}Forward Call Graph
                </div>
                <div
                  className={`top-menubar__menu-item${callPerspective === 'reverse' ? ' top-menubar__menu-item--active' : ''}`}
                  onClick={() => { setCallPerspective('reverse'); closeAll(); }}
                >
                  {callPerspective === 'reverse' ? '✔ ' : '  '}Reverse Call Graph
                </div>
                <div className="top-menubar__menu-sep" />
                <div className="top-menubar__menu-section">Cycle Display</div>
                <div
                  className={`top-menubar__menu-item${filterState.cycleMode === 'collapse' ? ' top-menubar__menu-item--active' : ''}`}
                  onClick={() => { setFilterState(p => ({ ...p, cycleMode: 'collapse' })); closeAll(); }}
                >
                  {filterState.cycleMode === 'collapse' ? '✔ ' : '  '}Collapse Large Cycles
                </div>
                <div
                  className={`top-menubar__menu-item${filterState.cycleMode === 'show' ? ' top-menubar__menu-item--active' : ''}`}
                  onClick={() => { setFilterState(p => ({ ...p, cycleMode: 'show' })); closeAll(); }}
                >
                  {filterState.cycleMode === 'show' ? '✔ ' : '  '}Expand All Cycles
                </div>
              </div>
            )}
          </div>
        )}

        {hasWorkspace && nodes.length > 0 && (
          <div className="top-menubar__item">
            <button
              className={`top-menubar__btn${openMenu === 'export' ? ' top-menubar__btn--open' : ''}`}
              onClick={e => { e.stopPropagation(); setOpenMenu(openMenu === 'export' ? null : 'export'); }}
              id="menu-export"
            >
              Export{selectedNodes.size > 0 ? ` (${selectedNodes.size})` : ''}
            </button>
            {openMenu === 'export' && (
              <div className="top-menubar__dropdown">
                <div className="top-menubar__menu-item" onClick={() => { onExportJSON(); closeAll(); }}>Export as JSON</div>
                <div className="top-menubar__menu-item" onClick={() => { onExportSVG(); closeAll(); }}>Export as SVG</div>
                {selectedNodes.size > 0 && (
                  <div className="top-menubar__menu-section">{selectedNodes.size} nodes selected (shift-click)</div>
                )}
              </div>
            )}
          </div>
        )}

        <div className="top-menubar__spacer" />

        {loading && (
          <span style={{ fontSize: 11, color: '#666', paddingRight: 12, fontFamily: 'var(--font-mono)', animation: 'pulse 1.5s infinite' }}>
            {loading}
          </span>
        )}

        <UpdateButton updates={updates} />

        <div className="top-menubar__item">
          <button
            className={`top-menubar__btn${openMenu === 'settings' ? ' top-menubar__btn--open' : ''}`}
            onClick={e => { e.stopPropagation(); setOpenMenu(openMenu === 'settings' ? null : 'settings'); }}
            id="menu-settings"
          >
            ⚙
          </button>
          {openMenu === 'settings' && (
            <div className="top-menubar__dropdown top-menubar__dropdown--right">
              <div className="top-menubar__menu-item" onClick={() => { onOpenSettings(); closeAll(); }}>Configuration...</div>
              <div className="top-menubar__menu-item" onClick={() => { onOpenAbout(); closeAll(); }}>About Loom</div>
            </div>
          )}
        </div>
      </nav>

      {githubModalOpen && (
        <div className="top-menubar__github-modal-overlay" onClick={() => setGithubModalOpen(false)}>
          <div className="top-menubar__github-modal" onClick={e => e.stopPropagation()}>
            <h3>Clone GitHub Repository</h3>
            <div className="top-menubar__github-modal-row">
              <input
                className="top-menubar__github-input"
                placeholder="https://github.com/user/repo"
                value={githubUrlInput}
                onChange={e => setGithubUrlInput(e.target.value)}
                onKeyDown={e => e.key === 'Enter' && handleGithubSubmit()}
                autoFocus
                id="menubar-github-input"
              />
              <button className="top-menubar__github-submit" onClick={handleGithubSubmit} id="menubar-github-submit">
                Analyze
              </button>
              <button className="top-menubar__github-cancel" onClick={() => setGithubModalOpen(false)}>
                Cancel
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}

/** Resolves once the backend answers. It starts together with the window. */
async function backendReady() {
  for (let tries = 0; ; tries++) {
    try {
      await fetch(`${API}/`);
      return;
    } catch (e) {
      if (tries >= 100) throw new Error('The Loom backend did not start.');
      await new Promise(resolve => setTimeout(resolve, 300));
    }
  }
}

/**
 * How far up and back to look down on a flat group of nodes so that it fits,
 * labels included. Sizes are measured from the middle of the group.
 */
function framingOffset(halfWidth, halfDepth, aspect) {
  const halfView = Math.tan((35 / 2) * (Math.PI / 180));  // cameras use fov 35
  const fit = Math.max((halfWidth + 6) / aspect, (halfDepth + 6) * 0.75) / halfView;
  const distance = Math.max(fit + halfDepth * 0.5, 50);
  return [distance * 0.66, distance * 0.75];
}

/** Camera of the call graph. Moves to fit the graph whenever its size changes. */
function CallGraphCamera({ width, depth }) {
  const controls = useRef();
  const aspect = useThree(state => state.size.width / state.size.height);
  useEffect(() => {
    const frame = requestAnimationFrame(() => {
      const [up, back] = framingOffset(width / 2 + 8, depth / 2, aspect);
      controls.current?.setLookAt(0, up, depth / 2 + back, 0, 0, depth / 2, true);
    });
    return () => cancelAnimationFrame(frame);
  }, [width, depth, aspect]);
  return <CameraControls ref={controls} makeDefault minDistance={10} maxDistance={1000} />;
}

/**
 * Camera of the main graph. Moves to the selected node, and shows its members
 * as well if it has any (`reach` is how far out they lie). Without a selection
 * it goes back to the overview. Raise `focusSignal` to focus the same node again.
 */
function CameraHandler({ selected, layout, reach, sphereRadius, focusSignal, dockOpen }) {
  const controls = useRef();
  const aspect = useThree(state => state.size.width / state.size.height);
  const invalidate = useThree(state => state.invalidate);
  useEffect(() => {
    // The controls do not exist until the scene is drawn once, for example
    // right after returning from the call graph
    const rafId = requestAnimationFrame(() => {
      if (selected && layout[selected.id]) {
        const [x, y, z] = layout[selected.id];
        let zOffset = dockOpen ? 15 : 50;
        let yOffset = dockOpen ? 2 : 10;
        if (reach > 0) {
          [yOffset, zOffset] = framingOffset(reach, reach, aspect);
        }
        controls.current?.setLookAt(x, y + yOffset, z + zOffset, x, y, z, true);
      } else if (!selected) {
        const defaultDistance = sphereRadius * 3.5;
        const defaultHeight   = sphereRadius * 2;
        const glide = Object.keys(layout).length > 0; // nobody sees it in an empty graph
        controls.current?.setLookAt(0, defaultHeight, defaultDistance, 0, 0, 0, glide);
      }
      invalidate(); // large graphs are only drawn on demand
    });
    return () => cancelAnimationFrame(rafId);
  }, [selected, layout, reach, aspect, sphereRadius, focusSignal, dockOpen, invalidate]);
  return <CameraControls ref={controls} makeDefault minDistance={10} maxDistance={sphereRadius * 10} />;
}

// Up to this many nodes float gently, and each is drawn on its own
const MAX_SINGLE_NODES = 150;
const isLarge = (view) => view.nodes.length > MAX_SINGLE_NODES;

/**
 * Everything in the main graph; `view` comes from createLayout().view(). It is
 * memoised, or each key typed in the chat and each word of an answer would
 * rebuild every sphere and line. Pass callbacks through useStable().
 */
const MapScene = React.memo(function MapScene({
  view, sphereRadius, selected, selectedNodes, onNodeClick, focusSignal, dockOpen,
}) {
  const { positions } = view;
  // Larger groups are seen from further away, so their labels grow with them
  const labelScale = Math.min(Math.max(view.reach / 20, 1), 1.4);
  return (
    <Suspense fallback={null}>
      <CameraHandler selected={selected} layout={positions} reach={view.reach} sphereRadius={sphereRadius} focusSignal={focusSignal} dockOpen={dockOpen} />
      <PerspectiveCamera makeDefault position={[0, sphereRadius * 2, sphereRadius * 2.8]} fov={35} far={10000} />
      <ambientLight intensity={0.15} />
      <pointLight position={[20, 100, 20]} intensity={2.5} color="#a3ff5c" />
      {isLarge(view) ? (
        <LargeGraph
          view={view} labelScale={labelScale}
          selected={selected} selectedNodes={selectedNodes} onNodeClick={onNodeClick}
        />
      ) : (
        <>
          {view.nodes.map(n => {
            const isMultiSelected = selectedNodes.has(n.id);
            const nodeColor = nodeColorOf(n, selected);

            return positions[n.id] && (
              <Float key={`${n.id}-${isMultiSelected}`} position={positions[n.id]} speed={2}>
                {isMultiSelected && (
                  <mesh>
                    <ringGeometry args={[
                      (n.type === "root" ? 3.5 : n.type === "file" ? 2.2 : 0.8) * 1.3,
                      (n.type === "root" ? 3.5 : n.type === "file" ? 2.2 : 0.8) * 1.5,
                      32
                    ]} />
                    <meshBasicMaterial color="#00ffff" transparent opacity={0.8} />
                  </mesh>
                )}
                <mesh onClick={(e) => onNodeClick(e, n)}>
                  <sphereGeometry args={[n.type === "root" ? 3.5 : n.type === "file" ? 2.2 : 0.8]} />
                  <meshStandardMaterial
                    color={nodeColor}
                    emissive={nodeColor}
                    emissiveIntensity={selected?.id === n.id ? 3 : 1.5}
                  />
                </mesh>
                <Billboard position={[0, 4, 0]}>
                  <Label fontSize={0.8 * labelScale} color="#e8e8ea">{n.label}</Label>
                </Billboard>
              </Float>
            );
          })}
          {view.links.map((l, i) => (
            <Line
              key={i}
              points={[positions[l.source], positions[l.target]]}
              color={l.type === 'call' ? '#a3ff5c' : '#8a8a96'}
              lineWidth={l.type === 'call' ? 1.5 : 0.8}
              transparent
              opacity={0.65}
            />
          ))}
          <ContactShadows position={[0, -40, 0]} opacity={0.3} scale={200} blur={2.5} far={40} />
        </>
      )}
    </Suspense>
  );
});

/** The same function on every render, which always runs the latest `fn`. */
function useStable(fn) {
  const latest = useRef(fn);
  useLayoutEffect(() => { latest.current = fn; });
  return useCallback((...args) => latest.current(...args), []);
}

/**
 * The whole window: checks that Ollama is there, then shows the
 * welcome screen or the open repository. Holds the state that the sidebar, the
 * graphs, the inspectors and the bottom dock share.
 *
 * `view` is 'map' (main graph) or 'callers' (call graph of one function, in
 * either direction). `dialog` is what covers it: 'settings', 'about' or null.
 */
export default function App() {
  const [ollamaReady, setOllamaReady] = useState(false);

  const updates = useUpdates();
  const [view, setView] = useState("map");
  const [dialog, setDialog] = useState(null);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [leftWidth, setLeftWidth]   = useState(260);
  const [rightWidth, setRightWidth] = useState(360);
  const [inspectorCollapsed, setInspectorCollapsed] = useState(false);
  const [cameraFocusSignal, setCameraFocusSignal] = useState(0);

  // Bottom dock
  const [dockOpen, setDockOpen]       = useState(false);
  const [dockHeight, setDockHeight]   = useState(320);
  const [dockTab, setDockTab]         = useState('source'); // 'source' | 'chat'

  // What the source tab shows. Selecting another node leaves it alone: only
  // "View Source" and Ctrl+1 replace it.
  const [openDocument, setOpenDocument] = useState(null); // { node, code, language }

  // AI chat. The conversation continues when another node is selected.
  const [chatMessages, setChatMessages] = useState([]);   // [{role, content}]
  const [chatInput, setChatInput]       = useState('');
  const [chatLoading, setChatLoading]   = useState(false);
  // Why the assistant cannot answer: { status, pending }, where `pending` is
  // the question to answer once Ollama runs
  const [ollamaNotice, setOllamaNotice] = useState(null);
  // The node that the last question was about. The chat points it out when
  // another one is selected.
  const [chatContextNode, setChatContextNode] = useState(null);

  const [config, setConfig] = useState({
    ollamaHost: "http://127.0.0.1:11434",
    customGitPath: ""
  });

  // The open repository
  const [nodes, setNodes] = useState([]);
  const [links, setLinks] = useState([]);
  const [skipped, setSkipped] = useState(NOTHING_SKIPPED); // what Git ignores
  const [includeIgnored, setIncludeIgnored] = useState(false);
  const [repoPath, setRepoPath] = useState("");
  const [loading, setLoading] = useState(null); // what Loom is busy with, as text

  // Raised whenever the workspace changes, so a slow scan cannot fill the
  // graph after it was closed or replaced
  const scanIdRef = useRef(0);

  const workspaceName = useMemo(
    () => repoPath ? repoPath.replace(/\\/g, '/').split('/').pop() || repoPath : null,
    [repoPath]
  );

  // Selection, and the AI analysis of the selected node
  const [selected, setSelected] = useState(null);
  const abortRef = useRef(null); // stops the analysis of the previous node
  const [details, setDetails] = useState("");
  const [leftOut, setLeftOut] = useState(0); // lines the explanation could not take into account
  const [analysisFailed, setAnalysisFailed] = useState(false); // because of Ollama, see ollamaNotice
  const [canAnalyse, setCanAnalyse] = useState(false); // nothing is saved for this node yet

  // Filters of the main graph
  const [hiddenLangs, setHiddenLangs] = useState(new Set());
  const [hiddenTypes, setHiddenTypes] = useState(new Set(HIDDEN_BY_DEFAULT));
  const [showRelationships, setShowRelationships] = useState(true);

  const [selectedNodes, setSelectedNodes] = useState(new Set()); // shift-clicked, to export only these

  const [openMenu, setOpenMenu] = useState(null); // 'workspace' | 'view' | 'export' | 'settings'
  const [clearingCache, setClearingCache] = useState(false);

  // Call graph
  const [callersGraphData, setCallersGraphData] = useState(null);
  const [callersSourceFile, setCallersSourceFile] = useState(null);
  const [callersLoading, setCallersLoading] = useState(false);
  const [callersDepth, setCallersDepth] = useState(2);
  const [expandedSCCs, setExpandedSCCs] = useState(new Set());
  const [hoveredCycleNode, setHoveredCycleNode] = useState(null);
  const [inspectorNode, setInspectorNode] = useState(null);
  const [callPerspective, setCallPerspective] = useState("reverse"); // 'reverse' | 'forward'

  const [filterState, setFilterState] = useState({
    ...DEFAULT_FILTER_STATE,
    maxDepth: 10
  });

  const [keybinds, setKeybinds] = useState({
    forward: 'f',
    reverse: 'r',
    toggleSCC: 's',
    export: 'e'
  });

  const filteredGraph = useMemo(() => {
    if (!callersGraphData) return null;
    const filterConfig = { ...filterState, expandedSCCs };
    return applyFilters(callersGraphData.nodes, callersGraphData.edges, filterConfig);
  }, [callersGraphData, filterState, expandedSCCs]);

  /** Resizes the dock while its top edge is dragged. Opens it if needed. */
  const startDockResize = useCallback((e) => {
    e.preventDefault();
    const startY = e.clientY;
    const startHeight = dockHeight;
    const maxH = window.innerHeight * 0.8;

    // Its height is animated otherwise, and lags behind the pointer
    const dockEl = document.querySelector('.bottom-dock');
    if (dockEl) dockEl.classList.add('no-transition');

    const onMove = (ev) => {
      const deltaY = startY - ev.clientY;
      const next = Math.max(140, Math.min(maxH, startHeight + deltaY));
      setDockHeight(next);
      if (!dockOpen && next > 140) setDockOpen(true);
    };

    const onUp = () => {
      document.removeEventListener('mousemove', onMove);
      document.removeEventListener('mouseup', onUp);
      document.body.style.cursor = '';
      document.body.style.userSelect = '';
      if (dockEl) dockEl.classList.remove('no-transition');
      // The source editor only adapts to its new size on this event
      window.dispatchEvent(new Event('resize'));
    };

    document.body.style.cursor = 'ns-resize';
    document.body.style.userSelect = 'none';
    document.addEventListener('mousemove', onMove);
    document.addEventListener('mouseup', onUp);
  }, [dockHeight, dockOpen]);

  /** Shows the source of a node in the dock. */
  const openSource = useCallback(async (node) => {
    if (!node) return;
    const language = syntaxOf(isSymbol(node) ? node.id.split(':')[1] : node.label) || 'plaintext';

    let code = node.code;
    if (!code) {
      const isGithub = isGithubRepositoryUrl(repoPath);
      const filePath = isGithub ? (node.id.split(':')[1] || node.label) : repoPath.replace(/\\/g, "/") + "/" + (node.id.split(':')[1] || node.label);
      try {
        const res = await fetch(`${API}/node-source`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ node_id: node.id, file_path: filePath })
        });
        const data = await res.json();
        if (data.code) code = data.code;
      } catch (e) {}
    }

    setOpenDocument({
      node,
      code: code || '// Source not available',
      language
    });
    setDockTab('source');
    setDockOpen(true);
  }, [repoPath]);

  // The buttons and shortcuts for the dock close it again if it already shows
  // what they are for
  const showsSource = dockOpen && dockTab === 'source' && !!selected && openDocument?.node.id === selected.id;
  const showsChat = dockOpen && dockTab === 'chat';

  const toggleSource = useCallback(() => {
    if (showsSource) setDockOpen(false);
    else openSource(selected);
  }, [showsSource, openSource, selected]);

  const toggleChat = useCallback(() => {
    if (!showsChat) setDockTab('chat');
    setDockOpen(!showsChat);
  }, [showsChat]);

  /** What the AI is told about the selection. ChatRequest in server/main.py. */
  const buildChatContext = useCallback(() => {
    if (!selected) {
      return {
        repoPath,
        view,
        nodeCount: nodes.length
      };
    }

    const context = {
      nodeId: selected.id,
      nodeLabel: selected.label,
      nodeType: selected.type,
      filePath: selected.id.split(':')[1] || selected.label,
      code: selected.code,
    };

    if (view === 'callers' && callersGraphData) {
      context.neighbors = {
        perspective: callPerspective,
        nodes: callersGraphData.nodes.map(n => n.label)
      };
    } else {
      const relatedLinks = links.filter(l => l.source === selected.id || l.target === selected.id);
      context.neighbors = relatedLinks.map(l => ({
        type: l.type,
        target: l.target === selected.id ? l.source : l.target
      }));
    }

    return context;
  }, [selected, repoPath, view, nodes.length, callersGraphData, callPerspective, links]);

  /** Sends a question to the AI, about the selected node. */
  const sendChatMessage = async (msg) => {
    if (!msg.trim() || chatLoading) return;

    const context = buildChatContext();
    setChatContextNode(selected);

    const newMessages = [...chatMessages, { role: 'user', content: msg }];
    setChatInput('');
    await requestAnswer(newMessages, context);
  };

  /**
   * Streams the answer to the last message into the chat. `detailed` asks for a
   * longer one. An answer keeps its `context`, to be asked again about the same
   * node, and `other`, its longer or shorter version. `previous` is the answer
   * it replaces, which comes back if there is no new one.
   */
  const requestAnswer = async (messages, context, { detailed = false, other, previous } = {}) => {
    setChatMessages(messages);
    setOllamaNotice(null);
    setChatLoading(true);
    let answer = '';
    let extras = {}; // `chain` and `left_out`, which come before the answer
    const showAnswer = (content) => setChatMessages(
      [...messages, { role: 'assistant', content, context, detailed, other, ...extras }]);

    try {
      const res = await fetch(`${API}/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          messages: messages.map(({ role, content }) => ({ role, content })), context, detailed
        })
      });
      if (!res.ok) throw new Error(`Server returned ${res.status}`);

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n');
        buffer = lines.pop();
        for (const line of lines) {
          if (!line.startsWith('data: ')) continue;
          const evt = JSON.parse(line.slice(6));
          if (evt.error) throw new Error(evt.error);
          if (evt.chain || evt.left_out) extras = { chain: evt.chain, leftOut: evt.left_out };
          if (evt.content) {
            answer += evt.content;
            showAnswer(answer);
          }
        }
      }
    } catch (e) {
      if (e.message.includes(OLLAMA_OFFLINE)) {
        if (previous) setChatMessages([...messages, previous]);
        setOllamaNotice({
          status: await whyOllamaIsOffline(),
          pending: { messages, context, options: { detailed, other, previous } },
        });
      } else if (MODEL_MISSING.test(e.message)) {
        setOllamaNotice({ status: 'no-model', pending: null });
      } else {
        showAnswer(`${answer}${answer && '\n\n'}**Error:** ${e.message}`);
      }
    } finally {
      setChatLoading(false);
    }
  };

  /** Asks the last question again, for a new answer of the same length. */
  const regenerateAnswer = useStable(() => {
    const previous = chatMessages.at(-1);
    const { context, detailed, other } = previous;
    requestAnswer(chatMessages.slice(0, -1), context, { detailed, other, previous });
  });

  /** Switches the last answer between short and detailed. Each is only written once. */
  const toggleAnswerDetail = useStable(() => {
    const { other, ...previous } = chatMessages.at(-1);
    const question = chatMessages.slice(0, -1);
    if (other) setChatMessages([...question, { ...other, other: previous }]);
    else requestAnswer(question, previous.context, { detailed: !previous.detailed, other: previous, previous });
  });

  /** Why there is no answer from Ollama: 'unreachable', 'stopped' or 'missing'. */
  const whyOllamaIsOffline = async () => {
    // A server on another computer cannot be started or checked from here
    if (!/\/\/(localhost|127\.0\.0\.1|0\.0\.0\.0|\[::1\])/.test(config.ollamaHost || '//localhost')) return 'unreachable';
    return (await checkOllamaInstalled()) ? 'stopped' : 'missing';
  };

  const isOllamaRunning = async () => {
    try {
      return (await (await fetch(`${API}/ollama-status`)).json()).running;
    } catch {
      return false;
    }
  };

  // Say what is wrong as soon as the assistant is opened, not after a question
  useEffect(() => {
    if (!dockOpen || dockTab !== 'chat') return;
    let closed = false;
    (async () => {
      const running = await isOllamaRunning();
      const status = running ? null : await whyOllamaIsOffline();
      if (closed) return;
      setOllamaNotice(prev => {
        if (prev?.status === 'starting') return prev;
        return status && { status, pending: prev?.pending ?? null };
      });
    })();
    return () => { closed = true; };
  }, [dockOpen, dockTab]); // eslint-disable-line react-hooks/exhaustive-deps

  /** Starts Ollama from the chat or the side panel, then does what needed it. */
  const startOllamaAndAnswer = async () => {
    const pending = ollamaNotice?.pending;
    setOllamaNotice({ status: 'starting', pending });
    try {
      await invoke("run_ollama_serve");
      for (let tries = 0; tries < 30 && !(await isOllamaRunning()); tries++) {
        await new Promise(resolve => setTimeout(resolve, 500));
      }
    } catch (e) {
      console.error('Failed to start Ollama:', e);
    }
    if (!(await isOllamaRunning())) {
      setOllamaNotice({ status: 'failed', pending });
      return;
    }
    if (pending) await requestAnswer(pending.messages, pending.context, pending.options);
    else setOllamaNotice({ status: 'ready', pending: null });
    retryAnalysis();
  };

  // Stable, so it goes by what is selected once Ollama runs
  const retryAnalysis = useStable(() => {
    if (analysisFailed && selected) analyse(selected);
  });

  // Keyboard shortcuts
  useEffect(() => {
    const handleKeyDown = (e) => {
      if (e.target.tagName === 'INPUT' || e.target.tagName === 'TEXTAREA') {
        if (e.key === 'Escape') e.target.blur();
        return;
      }
      if (dialog) {
        if (e.key === 'Escape') setDialog(null);
        return;
      }

      const key = e.key.toLowerCase();

      if (e.ctrlKey || e.metaKey) {
        if (key === 'b') {
          e.preventDefault();
          setSidebarCollapsed(c => !c);
          return;
        }
        if (key === 'j') {
          e.preventDefault();
          setDockOpen(o => !o);
          return;
        }
        if (key === '1') {
          e.preventDefault();
          toggleSource();
          return;
        }
        if (key === '2') {
          e.preventDefault();
          toggleChat();
          return;
        }
      }

      if (key === keybinds.forward) {
        setCallPerspective('forward');
      } else if (key === keybinds.reverse) {
        setCallPerspective('reverse');
      } else if (key === keybinds.toggleSCC) {
        setFilterState(prev => ({
          ...prev,
          cycleMode: prev.cycleMode === 'collapse' ? 'show' : 'collapse'
        }));
      } else if (key === keybinds.export) {
        if (nodes.length > 0) setOpenMenu(menu => menu === 'export' ? null : 'export');
      } else if (key === 'escape') {
        // Closes one thing at a time, starting with the topmost
        if (openMenu) {
          setOpenMenu(null);
          return;
        }
        
        if (dockOpen) {
          setDockOpen(false);
          return;
        }

        if (view === 'callers') {
          const targetNode = inspectorNode || selected;
          setView('map');
          setInspectorNode(null);
          setCallersGraphData(null);
          setCallersSourceFile(null);
          if (targetNode) {
            const targetId = targetNode.id;
            const targetName = targetNode.name || targetNode.label;
            setTimeout(() => {
              let mainNode = nodes.find(n => n.id === targetId);
              if (!mainNode && targetName) {
                mainNode = nodes.find(
                  n => n.label === targetName && isCallable(n)
                );
              }
              if (mainNode) {
                setSelected(null);
                setTimeout(() => setSelected(mainNode), 50);
              }
            }, 150);
          }
          return;
        }
        
        if (view === 'map' && selected) {
          if (!inspectorCollapsed) {
            setInspectorCollapsed(true);
          } else {
            // Step out one level: method -> class -> file -> overview
            const parent = isSymbol(selected) && nodes.find(n => n.id === selected.parent);
            if (parent) {
              setSelected(parent);
              return;
            }
            setSelected(null);
          }
        }
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [
    keybinds, view, selected, inspectorNode, nodes, 
    openMenu, dialog, dockOpen, inspectorCollapsed, toggleSource, toggleChat
  ]);

  /** Sends the settings to the backend, which keeps them until Loom closes. */
  const updateBackendConfig = async (newConfig) => {
    try {
      await fetch(`${API}/update-config`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(newConfig)
      });
    } catch (e) { console.error("Config sync failed", e); }
  };

  /** Starts Ollama from the settings. */
  const startOllama = async () => {
    try {
      await invoke("run_ollama_serve");
      alert("Ollama initialization signal sent.");
    } catch (e) { alert("Failed to start Ollama: " + e); }
  };

  /** Resizes the sidebar while its edge is dragged. */
  const startLeftResize = useCallback((e) => {
    e.preventDefault();
    const startX     = e.clientX;
    const startWidth = leftWidth;
    const onMove = (ev) => {
      const next = Math.max(160, Math.min(540, startWidth + ev.clientX - startX));
      setLeftWidth(next);
    };
    const onUp = () => {
      document.removeEventListener('mousemove', onMove);
      document.removeEventListener('mouseup',   onUp);
      document.body.style.cursor     = '';
      document.body.style.userSelect = '';
    };
    document.body.style.cursor     = 'ew-resize';
    document.body.style.userSelect = 'none';
    document.addEventListener('mousemove', onMove);
    document.addEventListener('mouseup',   onUp);
  }, [leftWidth]);

  /** Resizes the inspector while its edge is dragged: left makes it wider. */
  const startRightResize = useCallback((e) => {
    e.preventDefault();
    const startX     = e.clientX;
    const startWidth = rightWidth;
    const onMove = (ev) => {
      const next = Math.max(240, Math.min(640, startWidth + startX - ev.clientX));
      setRightWidth(next);
    };
    const onUp = () => {
      document.removeEventListener('mousemove', onMove);
      document.removeEventListener('mouseup',   onUp);
      document.body.style.cursor     = '';
      document.body.style.userSelect = '';
    };
    document.body.style.cursor     = 'ew-resize';
    document.body.style.userSelect = 'none';
    document.addEventListener('mousemove', onMove);
    document.addEventListener('mouseup',   onUp);
  }, [rightWidth]);

  /** Saves a file as a download, when Loom runs in a browser. */
  const downloadFallback = (filename, content, mimeType = 'text/plain') => {
    const blob = new Blob([content], { type: mimeType });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  };

  /** Saves the visible call graph, or else the main graph or its selected nodes. */
  const exportJSON = async () => {
    try {
      let exportData;
      let filename;

      if (view === 'callers' && callersGraphData) {
        exportData = {
          schema_version: "1.0",
          meta: {
            repo: repoPath.split('/').pop() || "graph",
            generated_at: new Date().toISOString(),
            type: callPerspective === 'forward' ? 'forward_call_graph' : 'reverse_call_graph'
          },
          nodes: callersGraphData.nodes.map(n => ({
            id: n.id,
            name: n.name,
            file: n.fileId || ''
          })),
          edges: callersGraphData.edges.map(e => ({
            from: e.caller,
            to: e.callee,
            type: 'call'
          }))
        };
        filename = `${callPerspective}_callgraph_export.json`;
      } else {
        const nodeIds = selectedNodes.size > 0 ? Array.from(selectedNodes) : [];
        const res = await fetch(`${API}/export-graph`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ node_ids: nodeIds })
        });
        exportData = await res.json();
        if (exportData.error) throw new Error(exportData.error);
        filename = `${exportData.meta?.repo || "graph"}_export.json`;
      }

      const content = JSON.stringify(exportData, null, 2);

      try {
        const filePath = await save({
          filters: [{ name: "JSON", extensions: ["json"] }],
          defaultPath: filename
        });
        if (filePath) {
          await writeTextFile(filePath, content);
        }
      } catch {
        downloadFallback(filename, content, 'application/json');
      }
    } catch (e) {
      alert("Export failed: " + e.message);
    }
  };

  /** Like exportJSON(), but as a flat drawing. */
  const exportSVG = async () => {
    try {
      let targetNodes, targetLinks, positions;

      const HORIZONTAL_SPACING = 400;
      const VERTICAL_SPACING = 250;

      if (view === 'callers' && callersGraphData && filteredGraph) {
        // One row for each depth, centered
        targetNodes = filteredGraph.nodes;
        targetLinks = filteredGraph.edges.map(e => ({ source: e.caller, target: e.callee, type: 'call' }));

        positions = {};
        const nodesByDepth = {};
        targetNodes.forEach(n => {
          const depth = n.depth || 0;
          if (!nodesByDepth[depth]) nodesByDepth[depth] = [];
          nodesByDepth[depth].push(n);
        });

        Object.entries(nodesByDepth).forEach(([depth, nodes]) => {
          const totalWidth = (nodes.length - 1) * HORIZONTAL_SPACING;
          const startX = -totalWidth / 2;
          nodes.forEach((n, i) => {
            positions[n.id] = [startX + i * HORIZONTAL_SPACING, parseInt(depth) * VERTICAL_SPACING];
          });
        });
      } else {
        targetNodes = selectedNodes.size > 0
          ? filteredNodes.filter(n => selectedNodes.has(n.id))
          : filteredNodes;
        targetLinks = filteredLinks.filter(l =>
          targetNodes.some(n => n.id === l.source) && targetNodes.some(n => n.id === l.target)
        );
        positions = {};
        Object.entries(layoutPositions).forEach(([id, pos]) => {
          if (pos) {
            // Members lie flat around their parent; files are on a sphere
            positions[id] = [pos[0] * 5, (selected ? pos[2] : pos[1]) * 5];
          }
        });
      }

      // Push overlapping nodes apart, until none are left or it takes too long
      const MIN_DISTANCE = 80;
      const ITERATIONS = 50;
      const nodeIds = Object.keys(positions);

      for (let iter = 0; iter < ITERATIONS; iter++) {
        let moved = false;
        for (let i = 0; i < nodeIds.length; i++) {
          for (let j = i + 1; j < nodeIds.length; j++) {
            const id1 = nodeIds[i];
            const id2 = nodeIds[j];
            const p1 = positions[id1];
            const p2 = positions[id2];
            if (!p1 || !p2) continue;

            const dx = p2[0] - p1[0];
            const dy = p2[1] - p1[1];
            const dist = Math.sqrt(dx * dx + dy * dy);

            if (dist < MIN_DISTANCE && dist > 0) {
              const overlap = (MIN_DISTANCE - dist) / 2;
              const nx = dx / dist;
              const ny = dy / dist;
              p1[0] -= nx * overlap;
              p1[1] -= ny * overlap;
              p2[0] += nx * overlap;
              p2[1] += ny * overlap;
              moved = true;
            }
          }
        }
        if (!moved) break;
      }

      let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
      targetNodes.forEach(n => {
        const pos = positions[n.id];
        if (pos) {
          minX = Math.min(minX, pos[0]);
          maxX = Math.max(maxX, pos[0]);
          minY = Math.min(minY, pos[1]);
          maxY = Math.max(maxY, pos[1]);
        }
      });

      const padding = 200;
      const topPadding = 80; // labels are above their node
      const width = Math.max(maxX - minX + padding * 2, 800);
      const height = Math.max(maxY - minY + padding * 2 + topPadding, 600);
      const offsetX = -minX + padding;
      const offsetY = -minY + padding + topPadding;

      let svgContent = `<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}">
  <defs>
    <!-- Arrow marker for call edges -->
    <marker id="arrowhead" markerWidth="10" markerHeight="7" refX="10" refY="3.5" orient="auto" markerUnits="strokeWidth">
      <polygon points="0 0, 10 3.5, 0 7" fill="#a3ff5c"/>
    </marker>
    <marker id="arrowhead-gray" markerWidth="10" markerHeight="7" refX="10" refY="3.5" orient="auto" markerUnits="strokeWidth">
      <polygon points="0 0, 10 3.5, 0 7" fill="#666666"/>
    </marker>
  </defs>
  <style>
    .node { stroke-width: 2; }
    .label { font-family: 'JetBrains Mono', 'Courier New', monospace; font-size: 12px; fill: #e8e8ea; }
    .edge { stroke: #666666; stroke-width: 1.5; opacity: 0.7; }
    .edge-call { stroke: #a3ff5c; stroke-width: 2; }
  </style>
  <rect width="100%" height="100%" fill="#0a0a0b"/>
`;

      targetLinks.forEach(l => {
        const from = positions[l.source];
        const to = positions[l.target];
        if (from && to) {
          const x1 = from[0] + offsetX;
          const y1 = from[1] + offsetY;
          const x2 = to[0] + offsetX;
          const y2 = to[1] + offsetY;

          // Stop at the edge of the node, so that the arrow stays visible
          const dx = x2 - x1;
          const dy = y2 - y1;
          const len = Math.sqrt(dx * dx + dy * dy);
          const nodeRadius = 15;
          const arrowX2 = x2 - (dx / len) * nodeRadius;
          const arrowY2 = y2 - (dy / len) * nodeRadius;

          const isCall = l.type === 'call';
          const edgeClass = isCall ? 'edge edge-call' : 'edge';
          const markerId = isCall ? 'arrowhead' : 'arrowhead-gray';

          svgContent += `  <line class="${edgeClass}" x1="${x1}" y1="${y1}" x2="${arrowX2}" y2="${arrowY2}" marker-end="url(#${markerId})"/>
`;
        }
      });

      targetNodes.forEach(n => {
        const pos = positions[n.id];
        if (!pos) return;
        const x = pos[0] + offsetX;
        const y = pos[1] + offsetY;
        const r = n.type === "root" ? 20 : n.type === "file" ? 15 : 12;
        const color = view === 'callers' ? '#a3ff5c' : nodeColorOf(n, selected);

        svgContent += `  <circle cx="${x}" cy="${y}" r="${r + 3}" fill="${color}" opacity="0.2"/>
`;
        svgContent += `  <circle cx="${x}" cy="${y}" r="${r}" fill="${color}" class="node"/>
`;
        svgContent += `  <text class="label" x="${x}" y="${y - r - 8}" text-anchor="middle">${escapeXml(n.name || n.label)}</text>
`;
      });

      svgContent += `</svg>`;

      const filename = view === 'callers' ? 'callgraph_export.svg' : 'graph_export.svg';

      try {
        const filePath = await save({
          filters: [{ name: "SVG", extensions: ["svg"] }],
          defaultPath: filename
        });
        if (filePath) {
          await writeTextFile(filePath, svgContent);
        }
      } catch {
        downloadFallback(filename, svgContent, 'image/svg+xml');
      }
    } catch (e) {
      alert("SVG export failed: " + e.message);
    }
  };

  /** Selects a node, or with Shift adds it to the nodes to export. */
  const handleNodeClick = (e, node) => {
    e.stopPropagation();
    if (e.shiftKey) {
      setSelectedNodes(prev => {
        const next = new Set(prev);
        if (next.has(node.id)) {
          next.delete(node.id);
        } else {
          next.add(node.id);
        }
        return next;
      });
    } else {
      setSelectedNodes(new Set());
      setSelected(node);
    }
  };

  /**
   * Has the AI explain a node in the side panel, showing the text as it is
   * written. With `savedOnly` it just shows what the AI wrote earlier: the model
   * does one thing at a time, so an analysis nobody asked for delays the chat.
   */
  const analyse = async (node, { savedOnly = false } = {}) => {
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setCanAnalyse(false);
    setAnalysisFailed(false);
    setLeftOut(0);
    setDetails(savedOnly ? '' : "SCANNING...\n");
    if (!node) return;

    if (node.type === "file") {
      setDetails("SYSTEM: FILE NODE SELECTED.\n\nPress Ctrl+1 to view source, or Ctrl+2 to ask the AI Assistant about this file.");
      return;
    }

    const isGithub = isGithubRepositoryUrl(repoPath);
    const filePath = isGithub
      ? (node.id.split(':')[1] || node.label)
      : repoPath.replace(/\\/g, "/") + "/" + (node.id.split(':')[1] || node.label);

    if (isSymbol(node)) {
      try {
        const res = await fetch(`${API}/get-details`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            node_id: node.id,
            label: node.label,
            node_type: node.type,
            file_path: filePath,
            saved_only: savedOnly
          }),
          signal: controller.signal
        });

        if (!res.ok) {
          setDetails("SCAN FAILED: server returned " + res.status);
          return;
        }

        // Every event holds `content`, `error` or `done`
        const reader = res.body.getReader();
        const decoder = new TextDecoder();
        let accumulated = "";
        let buffer = "";

        setDetails("");

        while (true) {
          const { done, value } = await reader.read();
          if (done) break;
          if (controller.signal.aborted) break;

          buffer += decoder.decode(value, { stream: true });
          const lines = buffer.split("\n");
          buffer = lines.pop(); // the last line may be incomplete

          for (const line of lines) {
            if (!line.startsWith("data: ")) continue;
            try {
              const evt = JSON.parse(line.slice(6));
              if (evt.error) {
                const status = evt.error.includes(OLLAMA_OFFLINE) ? await whyOllamaIsOffline()
                  : MODEL_MISSING.test(evt.error) ? 'no-model' : null;
                if (controller.signal.aborted) return;
                if (status) {
                  setDetails('');
                  setOllamaNotice(prev => prev?.status === 'starting' ? prev : { status, pending: prev?.pending ?? null });
                  setAnalysisFailed(true);
                } else {
                  setDetails("SCAN FAILED: " + evt.error);
                }
                return;
              }
              if (evt.left_out) setLeftOut(evt.left_out);
              if (evt.content) {
                accumulated += evt.content;
                setDetails(accumulated);
              }
              if (evt.missing) setCanAnalyse(true);
            } catch (_) {}
          }
        }
      } catch (e) {
        if (e.name === 'AbortError') return; // another node was selected
        setDetails("SCAN FAILED: " + (e.message || e));
      }
    }
  };

  // Whatever changes the selection, the side panel follows
  useEffect(() => {
    analyse(selected, { savedOnly: true });
  }, [selected]); // eslint-disable-line react-hooks/exhaustive-deps

  /**
   * Opens the call graph of a function: what calls it ('reverse') or what it
   * calls ('forward'), up to `depth` calls away.
   */
  const fetchCallersGraph = async (node, perspective = callPerspective, depth = null) => {
    if (!node) return;
    setCallersLoading(true);
    setCallersSourceFile(node.fileId);

    const targetDepth = depth || 2;
    setCallersDepth(targetDepth);
    setInspectorNode(node);

    setCallersGraphData(null);
    setExpandedSCCs(new Set());

    const endpoint = perspective === 'forward' ? `${API}/forward-call-flow` : `${API}/reverse-call-flow`;

    try {
      const res = await fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          function_id: node.id,
          maxDepth: targetDepth,
          maxNodes: 100
        })
      });
      const data = await res.json();

      if (data.error) {
        alert("Error fetching graph: " + data.error);
      } else {
        setCallersGraphData(data);
        // The returned node also has its file, depth and source
        setInspectorNode(data.nodes.find(n => n.id === node.id) || node);
        setView("callers");
      }
    } catch (e) {
      alert("Failed to fetch graph: " + e.message);
    }
    setCallersLoading(false);
  };

  // Close the call graph when a node in another file is selected
  useEffect(() => {
    if (callersGraphData && callersSourceFile) {
      const currentFile = selected?.id?.split(':')[1];
      if (currentFile && currentFile !== callersSourceFile) {
        setCallersGraphData(null);
        setCallersSourceFile(null);
        setView("map");
      }
    }
  }, [selected, callersGraphData, callersSourceFile]);

  // Load the other direction when it is switched in an open call graph
  useEffect(() => {
    if (view === 'callers' && inspectorNode) {
      fetchCallersGraph(inspectorNode, callPerspective);
    }
  }, [callPerspective]); // eslint-disable-line react-hooks/exhaustive-deps

  const layout = useMemo(() => createLayout(nodes, hiddenTypes, hiddenLangs), [nodes, hiddenTypes, hiddenLangs]);
  // Without relationships, nodes that are only there because they are called go too
  const graphView = useMemo(
    () => layout.view(selected, showRelationships ? links : []),
    [layout, selected, links, showRelationships]
  );
  const { nodes: filteredNodes, links: filteredLinks, positions: layoutPositions } = graphView;
  const { sphereRadius } = layout;
  const callGraphLayout = useMemo(() => layoutCallGraph(filteredGraph?.nodes || []), [filteredGraph]);
  // Graphs share their space with the side panels, so nothing hides behind them
  const inspectorWidth = !selected ? 0 : inspectorCollapsed ? 28 : rightWidth;
  const callGraphWidth = inspectorNode ? `(100% - ${CALL_PANEL_WIDTH})` : '100%';

  // Stable, or the main graph and the sidebar would render each time App does
  const onNodeClick = useStable(handleNodeClick);
  const onChainSelect = useStable((id) => {
    const node = nodes.find(n => n.id === id);
    if (node) setSelected(node);
  });
  const toggleIgnored = useStable(() => triggerScan(repoPath, !includeIgnored));
  const toggleSidebar = useCallback(() => setSidebarCollapsed(c => !c), []);

  // Stable, or the installers would run their checks on every render
  const handleOllamaReady = useCallback(() => setOllamaReady(true), []);

  // Reopen the last repository
  useEffect(() => {
    const last = localStorage.getItem(LAST_WORKSPACE_KEY);
    if (last) {
      setRepoPath(last);
      setTimeout(() => triggerScan(last), 300);
    }
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  /**
   * Opens a repository, given as a folder or a GitHub address, and remembers it.
   * `withIgnored` also scans files that Git ignores.
   */
  const triggerScan = useCallback(async (path, withIgnored = false) => {
    if (!path) return;
    const scanId = ++scanIdRef.current;
    setLoading('Scanning...');
    setSelected(null);
    setSelectedNodes(new Set());
    setDetails('');
    setView('map');
    const cleanPath = path.replace(/\\/g, '/');
    let endpoint = `${API}/map-repo?path=${encodeURIComponent(cleanPath)}`;
    const isGithub = isGithubRepositoryUrl(path);
    if (isGithub) {
      endpoint = `${API}/map-github?repo_url=${encodeURIComponent(path.trim())}`;
    }
    if (withIgnored) endpoint += '&include_ignored=true';
    try {
      await backendReady();
      if (isGithub) {
        const showProgress = (text) => { if (scanId === scanIdRef.current) setLoading(text); };
        await prepareGit(percent => showProgress(`Getting Git, only needed once: ${percent}%`));
        if (scanId !== scanIdRef.current) return;
        showProgress('Cloning...');
      }
      const res = await fetch(endpoint);
      const data = await res.json();
      if (scanId !== scanIdRef.current) return;
      if (data.error) throw new Error(data.error);
      setNodes(uniqueNodes(data.nodes || []));
      setLinks(data.links || []);
      setSkipped(data.skipped || NOTHING_SKIPPED);
      setIncludeIgnored(withIgnored);
      setRepoPath(path);
      localStorage.setItem(LAST_WORKSPACE_KEY, path);
      saveRecentWorkspace(path);
    } catch (e) {
      if (scanId !== scanIdRef.current) return;
      alert('Error: ' + e.message);
    }
    setLoading(null);
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  /** Lets the user pick a folder, and opens it. */
  const handleOpenFolder = useCallback(async () => {
    try {
      const selected = await openDialog({ directory: true, multiple: false, title: 'Open Repository Folder' });
      if (selected) {
        triggerScan(selected);
      }
    } catch (e) { console.error('Folder dialog failed:', e); }
  }, [triggerScan]);

  /** Closes the repository. The backend forgets its graph and deletes any clone. */
  const handleCloseWorkspace = useCallback(async () => {
    const scanId = ++scanIdRef.current;
    setLoading('Closing...');
    try {
      await fetch(`${API}/close-workspace`, { method: 'POST' });
    } catch { }
    if (scanId !== scanIdRef.current) return;
    setNodes([]);
    setLinks([]);
    setRepoPath('');
    setSelected(null);
    setDetails('');
    localStorage.removeItem(LAST_WORKSPACE_KEY);
    setView('map');
    setLoading(null);
  }, []);

  if (!ollamaReady) {
    return <OllamaInstaller onReady={handleOllamaReady} />;
  }

  const hasWorkspace = nodes.length > 0 || loading;

  return (
    <div className="app-shell">
      <TopMenuBar
        updates={updates}
        hasWorkspace={hasWorkspace}
        workspaceName={workspaceName}
        onOpenFolder={handleOpenFolder}
        onOpenGithub={url => triggerScan(url)}
        onCloseWorkspace={handleCloseWorkspace}
        view={view}
        callPerspective={callPerspective}
        setCallPerspective={setCallPerspective}
        filterState={filterState}
        setFilterState={setFilterState}
        onExportJSON={exportJSON}
        onExportSVG={exportSVG}
        onOpenSettings={() => setDialog('settings')}
        onOpenAbout={() => setDialog('about')}
        nodes={nodes}
        selectedNodes={selectedNodes}
        loading={loading}
        openMenu={openMenu}
        setOpenMenu={setOpenMenu}
      />

      <div className="app-body">
        {hasWorkspace && (
          <div style={{ position: 'relative', display: 'flex', flexShrink: 0, height: '100%' }}>
            <Sidebar
              nodes={nodes}
              selectedNodeId={selected?.id}
              onNodeSelect={setSelected}
              hiddenLangs={hiddenLangs}
              onHiddenLangsChange={setHiddenLangs}
              hiddenTypes={hiddenTypes}
              onHiddenTypesChange={setHiddenTypes}
              showRelationships={showRelationships}
              onShowRelationshipsChange={setShowRelationships}
              skipped={skipped}
              includeIgnored={includeIgnored}
              onToggleIgnored={toggleIgnored}
              workspaceName={workspaceName}
              collapsed={sidebarCollapsed}
              onToggleCollapse={toggleSidebar}
              width={sidebarCollapsed ? undefined : leftWidth}
            />
            {!sidebarCollapsed && (
              <div
                className="resize-handle resize-handle--left"
                onMouseDown={startLeftResize}
                title="Drag to resize"
              />
            )}
          </div>
        )}

        <div className="app-main-area">
          <div className="app-canvas-area">
          {loading && <div className="scan-loading-bar" />}

          {!hasWorkspace && (
            <WelcomeScreen
              onOpenFolder={path => path ? triggerScan(path) : handleOpenFolder()}
              onOpenGithub={url => triggerScan(url)}
            />
          )}

          {/* Settings and About */}
          {dialog === "settings" && (
            <div style={styles.overlay} onClick={() => setDialog(null)}>
              <div style={styles.modal} onClick={(e) => e.stopPropagation()}>
                <div style={styles.modalHeader}>
                  <span style={styles.modalTitle}>SYSTEM CONFIGURATION</span>
                  <button style={styles.closeBtn} onClick={() => setDialog(null)}>✕</button>
                </div>

                <div style={styles.modalBody}>
                  <div style={styles.formGroup}>
                    <label style={styles.label}>OLLAMA HOST</label>
                    <input
                      style={styles.settingsInput}
                      value={config.ollamaHost}
                      onChange={e => {
                        const newC = { ...config, ollamaHost: e.target.value };
                        setConfig(newC);
                        updateBackendConfig(newC);
                      }}
                      onFocus={(e) => e.target.style.borderColor = 'var(--accent-primary)'}
                      onBlur={(e) => e.target.style.borderColor = 'var(--border-default)'}
                    />
                    <button
                      style={styles.btnTertiary}
                      onClick={startOllama}
                      onMouseEnter={(e) => e.target.style.borderColor = 'var(--accent-primary)'}
                      onMouseLeave={(e) => e.target.style.borderColor = 'var(--border-default)'}
                    >
                      Re-initialize Ollama
                    </button>
                  </div>

                  <div style={styles.formGroup}>
                    <label style={styles.label}>CUSTOM GIT PATH</label>
                    <input
                      style={styles.settingsInput}
                      placeholder="Auto-detecting..."
                      value={config.customGitPath}
                      onChange={e => {
                        const newC = { ...config, customGitPath: e.target.value };
                        setConfig(newC);
                        updateBackendConfig(newC);
                      }}
                      onFocus={(e) => e.target.style.borderColor = 'var(--accent-primary)'}
                      onBlur={(e) => e.target.style.borderColor = 'var(--border-default)'}
                    />
                  </div>

                  <div style={styles.formGroup}>
                    <label style={styles.label}>KEYBOARD SHORTCUTS</label>
                    <div style={{ display: 'grid', gridTemplateColumns: '1fr 60px', gap: 'var(--space-sm)', alignItems: 'center' }}>
                      <span style={{ fontSize: '12px', color: 'var(--text-secondary)' }}>Forward Graph</span>
                      <input
                        style={{ ...styles.settingsInput, textAlign: 'center', padding: 'var(--space-xs)' }}
                        value={keybinds.forward}
                        maxLength={1}
                        onChange={e => setKeybinds(prev => ({ ...prev, forward: e.target.value.toLowerCase() }))}
                      />
                      <span style={{ fontSize: '12px', color: 'var(--text-secondary)' }}>Reverse Graph</span>
                      <input
                        style={{ ...styles.settingsInput, textAlign: 'center', padding: 'var(--space-xs)' }}
                        value={keybinds.reverse}
                        maxLength={1}
                        onChange={e => setKeybinds(prev => ({ ...prev, reverse: e.target.value.toLowerCase() }))}
                      />
                      <span style={{ fontSize: '12px', color: 'var(--text-secondary)' }}>Toggle SCC</span>
                      <input
                        style={{ ...styles.settingsInput, textAlign: 'center', padding: 'var(--space-xs)' }}
                        value={keybinds.toggleSCC}
                        maxLength={1}
                        onChange={e => setKeybinds(prev => ({ ...prev, toggleSCC: e.target.value.toLowerCase() }))}
                      />
                      <span style={{ fontSize: '12px', color: 'var(--text-secondary)' }}>Export Menu</span>
                      <input
                        style={{ ...styles.settingsInput, textAlign: 'center', padding: 'var(--space-xs)' }}
                        value={keybinds.export}
                        maxLength={1}
                        onChange={e => setKeybinds(prev => ({ ...prev, export: e.target.value.toLowerCase() }))}
                      />
                    </div>
                  </div>

                  <UpdateSettings updates={updates} styles={styles} />

                  <div style={styles.formGroup}>
                    <label style={styles.label}>GRAPH CACHE</label>
                    <p style={{ fontSize: '12px', color: 'var(--text-secondary)', margin: '0 0 var(--space-md) 0', lineHeight: 1.5 }}>
                      Loom keeps the graph of every project you scan, and the AI's explanations, in ~/.loom/graph_cache,
                      so they open instantly. Purging deletes all of them. Your code is not touched, and the next scan starts from scratch.
                    </p>
                    <button
                      id="btn-purge-cache"
                      style={{
                        width: '100%', padding: 'var(--space-md)',
                        background: clearingCache ? '#555' : '#ff5555',
                        border: 'none', color: '#fff', fontFamily: 'var(--font-mono)',
                        fontSize: '12px', fontWeight: 600, letterSpacing: '0.05em',
                        cursor: clearingCache ? 'not-allowed' : 'pointer', borderRadius: 2
                      }}
                      disabled={clearingCache}
                      onClick={async () => {
                        setClearingCache(true);
                        try {
                          const res = await fetch(`${API}/graph-cache`, { method: 'DELETE' });
                          const data = await res.json();
                          alert(data.status === 'ok'
                            ? `Graph cache purged: ${data.deleted} graph(s), ${(data.freed / 1e6).toFixed(1)} MB.`
                            : `Error: ${data.message}`);
                        } catch (e) { alert('Error: ' + e.message); }
                        setClearingCache(false);
                      }}
                    >
                      {clearingCache ? 'PURGING...' : 'PURGE GRAPH CACHE'}
                    </button>
                  </div>
                </div>
              </div>
            </div>
          )}

          {dialog === "about" && (
            <div style={styles.overlay} onClick={() => setDialog(null)}>
              <div style={styles.modal} onClick={(e) => e.stopPropagation()}>
                <div style={styles.modalHeader}>
                  <span style={styles.modalTitle}>ABOUT LOOM</span>
                  <button style={styles.closeBtn} onClick={() => setDialog(null)}>✕</button>
                </div>

                <div style={styles.modalBody}>
                  <p style={styles.aboutText}>
                    <strong>Loom</strong> - Code visualization and analysis tool<br />
                    Created by Dhruv Inamdar<br /><br />

                    <span style={styles.aboutSection}>LICENSING</span><br />
                    Loom uses Git to clone repositories. It is not part of this distribution: on Windows computers without Git, Loom downloads MinGit from the Git for Windows project (https://gitforwindows.org) when a repository is cloned for the first time. Git is licensed under the GNU General Public License, version 2.0.
                    <br /><br />
                    Loom itself is licensed under the Apache License, Version 2.0. A copy of this license is included with this distribution.<br /><br />

                    <span style={styles.aboutSection}>DISCLAIMER</span><br />
                    Loom is provided "as is", without warranties of any kind. The user assumes all risks associated with its use. The author is not liable for any damages arising from its use.
                  </p>
                </div>
              </div>
            </div>
          )}

          {/* Main graph */}
          {view === "map" && hasWorkspace && (
            <>
              {/* Inspector */}
              {view === "map" && selected && (
                inspectorCollapsed ? (
                  <div style={{
                    position: 'absolute', right: 0, top: 0, height: '100%',
                    width: '28px',
                    background: 'var(--bg-tertiary)',
                    borderLeft: '1px solid var(--border-default)',
                    zIndex: 500,
                    display: 'flex',
                    flexDirection: 'column',
                    alignItems: 'center',
                    paddingTop: 'var(--space-md)',
                    cursor: 'pointer',
                    transition: 'background var(--transition-fast)'
                  }}
                    onClick={() => setInspectorCollapsed(false)}
                    title="Show Inspector"
                  >
                    <span style={{ color: 'var(--text-tertiary)', fontSize: 16, userSelect: 'none', lineHeight: 1 }}>‹</span>
                  </div>
                ) : (
                  <div style={{ ...styles.inspector, width: rightWidth }}>
                    <div
                      className="resize-handle resize-handle--right"
                      onMouseDown={startRightResize}
                      title="Drag to resize"
                    />
                    <div style={styles.inspectorHeader}>
                      <span style={styles.inspectorTitle}>NODE INSPECTOR</span>
                      <div style={{ display: 'flex', gap: 'var(--space-xs)', alignItems: 'center' }}>
                        <button
                          title="Hide inspector"
                          style={styles.inspectorClose}
                          onClick={() => setInspectorCollapsed(true)}
                        >
                          ›
                        </button>
                        <button
                          style={styles.inspectorClose}
                          onClick={() => { setSelected(null); setInspectorCollapsed(false); }}
                          onMouseEnter={e => e.target.style.color = 'var(--accent-primary)'}
                          onMouseLeave={e => e.target.style.color = 'var(--text-tertiary)'}
                        >
                          ✕
                        </button>
                      </div>
                    </div>
                    <div style={styles.inspectorBody}>
                      <div style={styles.inspectorSection}>
                        <div style={styles.inspectorLabel}>TYPE</div>
                        <div style={styles.inspectorValue}>
                          {[selected.type, ...(selected.tags || [])].join(' · ')}
                        </div>
                      </div>

                      <div style={styles.inspectorSection}>
                        <div style={styles.inspectorLabel}>IDENTIFIER</div>
                        <div style={styles.inspectorValue}>{selected.label}</div>
                      </div>

                      <div style={styles.inspectorSection}>
                        <div style={styles.inspectorLabel}>ANALYSIS</div>
                        <div style={styles.inspectorDetails}>
                          <ReactMarkdown
                            components={{
                              p: ({node, ...props}) => <p style={{margin: '0 0 var(--space-sm) 0', lineHeight: 1.75}} {...props} />,
                              strong: ({node, ...props}) => <strong style={{color: 'var(--text-primary)', fontWeight: 600}} {...props} />,
                              em: ({node, ...props}) => <em style={{color: 'var(--accent-primary)', fontStyle: 'italic'}} {...props} />,
                              code: ({node, ...props}) => (
                                <code style={{
                                  background: 'var(--bg-secondary)',
                                  border: '1px solid var(--border-subtle)',
                                  borderRadius: '3px',
                                  padding: '1px var(--space-xs)',
                                  fontSize: '11px',
                                  fontFamily: 'monospace',
                                  color: 'var(--accent-secondary)',
                                  display: 'inline',
                                }} {...props} />
                              ),
                              // Code blocks: a `pre` around a `code`
                              pre: ({node, ...props}) => (
                                <pre style={{
                                  background: 'var(--bg-secondary)',
                                  border: '1px solid var(--border-subtle)',
                                  borderRadius: '4px',
                                  padding: 'var(--space-md)',
                                  fontSize: '11px',
                                  overflowX: 'auto',
                                  margin: 'var(--space-sm) 0',
                                  lineHeight: 1.5,
                                  fontFamily: 'monospace',
                                  color: 'var(--text-tertiary)',
                                }} {...props} />
                              ),
                              h1: ({node, ...props}) => <div style={{color: 'var(--text-primary)', fontWeight: 700, fontSize: '13px', marginBottom: 'var(--space-sm)', marginTop: 'var(--space-md)', letterSpacing: '0.05em', textTransform: 'uppercase'}} {...props} />,
                              h2: ({node, ...props}) => <div style={{color: 'var(--text-primary)', fontWeight: 600, fontSize: '12px', marginBottom: 'var(--space-xs)', marginTop: 'var(--space-md)'}} {...props} />,
                              h3: ({node, ...props}) => <div style={{color: 'var(--accent-primary)', fontWeight: 600, fontSize: '12px', marginBottom: 'var(--space-xs)', marginTop: 'var(--space-sm)'}} {...props} />,
                              ul: ({node, ...props}) => <ul style={{paddingLeft: 'var(--space-lg)', margin: 'var(--space-xs) 0 var(--space-sm) 0'}} {...props} />,
                              ol: ({node, ...props}) => <ol style={{paddingLeft: 'var(--space-lg)', margin: 'var(--space-xs) 0 var(--space-sm) 0'}} {...props} />,
                              li: ({node, ...props}) => <li style={{marginBottom: 'var(--space-xs)', lineHeight: 1.6}} {...props} />,
                              blockquote: ({node, ...props}) => <blockquote style={{borderLeft: '2px solid var(--accent-primary)', margin: 'var(--space-sm) 0', paddingLeft: 'var(--space-md)', color: 'var(--text-tertiary)', fontStyle: 'italic'}} {...props} />,
                              hr: () => <hr style={{border: 'none', borderTop: '1px solid var(--border-subtle)', margin: 'var(--space-md) 0'}} />,
                            }}
                          >
                            {details}
                          </ReactMarkdown>
                          {leftOut > 0 && isSymbol(selected) && <div className="left-out-note">{leftOutNote(leftOut)}</div>}
                          {analysisFailed && ollamaNotice && (
                            <OllamaNotice
                              status={ollamaNotice.status}
                              onStart={startOllamaAndAnswer}
                              onDismiss={() => setOllamaNotice(null)}
                            />
                          )}
                          {(canAnalyse || (analysisFailed && !ollamaNotice)) && (
                            <button style={styles.btnTertiary} onClick={() => analyse(selected)}>
                              Explain this
                            </button>
                          )}
                        </div>
                      </div>

                      <div style={{ ...styles.inspectorSection, display: 'flex', gap: 'var(--space-sm)', marginTop: 'var(--space-xs)' }}>
                        <button
                          style={{ ...styles.btnPrimary, flex: 1, padding: 'var(--space-sm)', fontSize: '11px' }}
                          onClick={toggleSource}
                          aria-pressed={showsSource}
                        >
                          ◫ {showsSource ? 'Hide Source' : 'View Source'}
                        </button>
                        {/* Files are too large for the model */}
                        {isSymbol(selected) && (
                          <button
                            style={{
                              ...styles.btnPrimary,
                              flex: 1,
                              padding: 'var(--space-sm)',
                              fontSize: '11px',
                              background: 'transparent',
                              border: '1px solid var(--accent-primary)',
                              color: 'var(--accent-primary)',
                            }}
                            onClick={toggleChat}
                            aria-pressed={showsChat}
                          >
                            ✦ {showsChat ? 'Hide AI' : 'Ask AI'}
                          </button>
                        )}
                      </div>

                      {isCallable(selected) && (
                        <div style={styles.inspectorSection}>
                          <button
                            style={styles.btnPrimary}
                            onClick={() => fetchCallersGraph(selected)}
                            disabled={callersLoading}
                          >
                            {callersLoading ? "Loading..." : "⚡ View Call Graph"}
                          </button>
                        </div>
                      )}
                    </div>
                  </div>
                )
              )}

              {/* Nothing moves in a large graph, nor in the empty one while Loom scans */}
              <Canvas frameloop={isLarge(graphView) || filteredNodes.length === 0 ? 'demand' : 'always'} onPointerMissed={(e) => { if (e.button !== 0) return; setSelected(null); }} style={{ ...styles.canvas, width: `calc(100% - ${inspectorWidth}px)` }}>
                <MapScene
                  view={graphView}
                  sphereRadius={sphereRadius}
                  selected={selected}
                  selectedNodes={selectedNodes}
                  onNodeClick={onNodeClick}
                  focusSignal={cameraFocusSignal}
                  dockOpen={dockOpen}
                />
              </Canvas>
            </>
          )}

          {view === "callers" && callersGraphData && (
            <>
              <div style={{ ...styles.callersControls, maxWidth: `calc(${callGraphWidth} - 2 * var(--space-lg))` }}>
                <button
                  onClick={() => {
                    const currentSelected = selected;
                    setView("map");
                    setCallersGraphData(null);
                    setCallersSourceFile(null);
                    if (currentSelected) {
                      setSelected(null);
                      setTimeout(() => setSelected(currentSelected), 100);
                    }
                  }}
                  style={styles.btnSecondary}
                >
                  ← Back
                </button>

                <div style={{
                  display: 'flex', alignItems: 'center', gap: 'var(--space-xs)',
                  padding: 'var(--space-xs) var(--space-md)',
                  background: callPerspective === 'forward' ? 'rgba(163,255,92,0.12)' : 'rgba(92,156,255,0.12)',
                  border: `1px solid ${callPerspective === 'forward' ? 'rgba(163,255,92,0.35)' : 'rgba(92,156,255,0.35)'}`,
                  borderRadius: 2, fontSize: '11px', fontFamily: 'var(--font-mono)',
                  fontWeight: 600,
                  color: callPerspective === 'forward' ? 'var(--accent-primary)' : '#5c9cff',
                  letterSpacing: '0.04em'
                }}>
                  {callPerspective === 'forward' ? '→ FORWARD' : '← REVERSE'}
                </div>

                <label style={styles.depthControl}>
                  Depth:
                  <input
                    type="number" min="1" max="10"
                    value={callersDepth}
                    onChange={(e) => setCallersDepth(parseInt(e.target.value) || 1)}
                    style={styles.depthInput}
                  />
                </label>
                <button
                  onClick={() => fetchCallersGraph(inspectorNode || selected, callPerspective, callersDepth)}
                  style={styles.btnPrimary}
                >
                  Refresh
                </button>

                <div style={{ marginLeft: 'auto', fontSize: '11px', color: 'var(--text-secondary)' }}>
                  {callersGraphData.metadata.nodeCount} nodes | {callersGraphData.metadata.edgeCount || 0} edges
                  {callersGraphData.metadata.truncated && ' | TRUNCATED'}
                  {callersGraphData.metadata.hasCycles && <span style={{ color: '#ff6b6b' }}> | ♻ CYCLES</span>}
                </div>
              </div>

              <Canvas onPointerMissed={() => { }} style={{ ...styles.canvas, width: `calc(${callGraphWidth})` }}>
                <Suspense fallback={null}>
                <CallGraphCamera width={callGraphLayout.width} depth={callGraphLayout.depth} />
                <PerspectiveCamera makeDefault position={[0, 50, 100]} fov={35} />
                <ambientLight intensity={0.15} />
                <pointLight position={[20, 100, 20]} intensity={2.5} color="#a3ff5c" />

                {/* Nodes */}
                {(() => {
                  if (!filteredGraph) return null;
                  const { nodes: filteredNodes } = filteredGraph;

                  const nodePositions = callGraphLayout.positions;

                  const visibleNodes = filteredNodes;

                  const toggleSCC = async (sccId, memberCount) => {
                    // In the desktop app, confirm() answers with a promise
                    if (memberCount > 10 && !expandedSCCs.has(sccId)
                      && !(await window.confirm(`This cycle has ${memberCount} functions. Show all?`))) return;
                    setExpandedSCCs(prev => {
                      const next = new Set(prev);
                      if (next.has(sccId)) next.delete(sccId);
                      else next.add(sccId);
                      return next;
                    });
                  };

                  const truncatePath = (path) => {
                    if (!path) return '';
                    const parts = path.replace(/\\/g, '/').split('/');
                    if (parts.length <= 2) return parts.join('/');
                    return '.../' + parts.slice(-2).join('/');
                  };

                  return visibleNodes.map((node) => {
                    const pos = nodePositions[node.id];
                    const isCenter = node.depth === 0;
                    const inCycle = node.inCycle;
                    const isExpanded = expandedSCCs.has(node.sccId);
                    const otherCount = (node.sccInfo?.memberCount || 1) - 1;

                    // Green in the center, red in a cycle, otherwise blue
                    const nodeColor = isCenter ? "#00ff88" : (inCycle ? "#ff6b6b" : "#2492ce");

                    // Whether to say how many called functions are not shown
                    const showComplexityBadge = node.truncatedCalls || (node.totalCallees && node.totalCallees > 10);
                    const hiddenChildCount = node.totalCallees ? Math.max(0, node.totalCallees - (visibleNodes.filter(n => n.depth === node.depth + 1).length)) : 0;
                    const showBadge = showComplexityBadge || (callPerspective === 'forward' && hiddenChildCount > 0 && !isCenter);

                    return (
                      <Float key={node.id} position={pos} speed={2}>
                        <mesh onClick={(e) => { e.stopPropagation(); setInspectorNode(node); }}>
                          <sphereGeometry args={[isCenter ? 3 : 1.5]} />
                          <meshStandardMaterial
                            color={nodeColor}
                            emissive={nodeColor}
                            emissiveIntensity={isCenter ? 3 : (inCycle ? 2.5 : 1.5)}
                          />
                        </mesh>
                        <Billboard position={[0, isCenter ? 5.5 : 4, 0]}>
                          <Label fontSize={0.8} color="#e8e8ea">{node.name}</Label>
                        </Billboard>
                        <Billboard position={[0, isCenter ? 4.2 : 2.7, 0]}>
                          <Label fontSize={0.45} color="#888">{truncatePath(node.fileId)}</Label>
                        </Billboard>
                        {node.isEntryPoint && (
                          <Billboard position={[0, -4, 0]}>
                            <Label fontSize={0.6} color="#ff4444">ENTRY</Label>
                          </Billboard>
                        )}
                        {inCycle && !node.isEntryPoint && (
                          <Billboard position={[0, -4, 0]}>
                            <mesh
                              onClick={(e) => { e.stopPropagation(); toggleSCC(node.sccId, node.sccInfo?.memberCount || 0); }}
                              onPointerOver={() => setHoveredCycleNode(node.id)}
                              onPointerOut={() => setHoveredCycleNode(null)}
                            >
                              <planeGeometry args={[3, 1]} />
                              <meshBasicMaterial transparent opacity={0} />
                            </mesh>
                            <Label fontSize={0.5} color="#ff6b6b">
                              {isExpanded ? "♻ ▼" : `♻ +${otherCount}`}
                            </Label>
                            {hoveredCycleNode === node.id && !isExpanded && (
                              <Html center style={{ pointerEvents: 'none' }}>
                                <div style={{
                                  background: 'rgba(0,0,0,0.85)',
                                  color: '#fff',
                                  padding: 'var(--space-sm) var(--space-md)',
                                  borderRadius: '4px',
                                  fontSize: '12px',
                                  whiteSpace: 'nowrap',
                                  transform: 'translateY(-30px)'
                                }}>
                                  Part of a larger cycle ({node.sccInfo?.memberCount || 0} functions). Click to expand.
                                </div>
                              </Html>
                            )}
                          </Billboard>
                        )}

                        {/* Calls more than is shown: click to continue from here */}
                        {!inCycle && showBadge && (
                          <Billboard position={[0, -3.5, 0]}>
                            <mesh onClick={(e) => {
                              e.stopPropagation();
                              // A selection in another file would close the call graph
                              const mainNode = nodes.find(n => n.id === node.id);
                              setSelected(mainNode || null);

                              fetchCallersGraph(node, callPerspective);
                            }}>
                              <planeGeometry args={[4, 1.2]} />
                              <meshBasicMaterial color="#333" transparent opacity={0.8} />
                            </mesh>
                            <Label fontSize={0.45} color="#fff" position={[0, 0, 0.1]}>
                              {node.truncatedCalls ? `+${node.totalCallees} (Truncated)` : `+${hiddenChildCount} more`}
                            </Label>
                          </Billboard>
                        )}
                      </Float>
                    );
                  });
                })()}

                {/* Calls, as lines with an arrow at the called function */}
                {(() => {
                  if (!filteredGraph) return null;
                  const { nodes: shownNodes, edges: filteredEdges } = filteredGraph;
                  const centerId = shownNodes.find(n => n.depth === 0)?.id;

                  const nodePositions = callGraphLayout.positions;

                  return filteredEdges.map((edge, i) => {
                    const callerPos = nodePositions[edge.caller];
                    const calleePos = nodePositions[edge.callee];
                    if (!callerPos || !calleePos) return null;

                    const dx = calleePos[0] - callerPos[0];
                    const dz = calleePos[2] - callerPos[2];
                    const angle = Math.atan2(dx, dz);

                    // The arrow's tip touches the called node (the centre one is bigger)
                    const calleeRadius = calleePos === nodePositions[centerId] ? 3 : 1.5;
                    const along = 1 - (calleeRadius + 1.2) / Math.hypot(dx, dz);
                    const arrowPos = [callerPos[0] + dx * along, 0, callerPos[2] + dz * along];

                    const edgeColor = edge.isCycleEdge ? "#ff6b6b" : "#a3ff5c";

                    return (
                      <group key={i}>
                        <Line
                          points={[callerPos, calleePos]}
                          color={edgeColor}
                          lineWidth={edge.isCycleEdge ? 3 : 2}
                          transparent
                          opacity={edge.isCycleEdge ? 1 : 0.8}
                        />
                        <mesh
                          position={arrowPos}
                          rotation={[Math.PI / 2, 0, -angle]}
                        >
                          <coneGeometry args={[0.6, 2, 8]} />
                          <meshStandardMaterial color={edgeColor} emissive={edgeColor} emissiveIntensity={2} />
                        </mesh>
                      </group>
                    );
                  });
                })()}

                <ContactShadows position={[0, -20, 0]} opacity={0.3} scale={100} blur={2.5} far={40} />
                </Suspense>
              </Canvas>

              {/* What the filters hide */}
              {filteredGraph && (filteredGraph.hiddenStats.nodes > 0 || filteredGraph.hiddenStats.sccs > 0) && (
                <div style={{ ...styles.hiddenIndicator, left: `calc(${callGraphWidth} / 2)` }}>
                  ⚠
                  {filteredGraph.hiddenStats.nodes > 0 && ` ${filteredGraph.hiddenStats.nodes} nodes hidden`}
                  {filteredGraph.hiddenStats.sccs > 0 && ` | 🔁 ${filteredGraph.hiddenStats.sccs} SCCs collapsed`}
                  <button
                    onClick={() => setFilterState({ ...DEFAULT_FILTER_STATE, expandedSCCs: new Set() })}
                    style={{
                      background: 'transparent',
                      border: '1px solid #ffc107',
                      color: '#ffc107',
                      padding: '2px var(--space-sm)',
                      fontSize: '10px',
                      cursor: 'pointer'
                    }}
                  >
                    Show all
                  </button>
                </div>
              )}

              {/* Inspector */}
              {inspectorNode && (
                <div style={styles.inspectorPanel}>
                  <div style={styles.inspectorPanelHeader}>
                    <span style={styles.inspectorPanelTitle}>
                      {inspectorNode.type === 'class' ? '📦' : '⚡'} {inspectorNode.name}
                    </span>
                    <button
                      onClick={() => setInspectorNode(null)}
                      style={styles.inspectorCloseBtn}
                    >×</button>
                  </div>
                  <div style={styles.inspectorMeta}>
                    {inspectorNode.fileId && <span style={styles.inspectorMetaItem}>📁 {inspectorNode.fileId}</span>}
                    {inspectorNode.depth !== undefined && <span style={styles.inspectorMetaItem}>📊 Depth: {inspectorNode.depth}</span>}
                    {inspectorNode.inCycle && <span style={{ ...styles.inspectorMetaItem, color: '#ff6b6b' }}>♻ In Cycle</span>}
                  </div>
                  <div style={styles.inspectorActions}>
                    <button
                      onClick={() => {
                        const nodeId = inspectorNode.id;
                        const nodeName = inspectorNode.name;
                        setView("map");
                        setInspectorNode(null);
                        // Wait until the main graph is back
                        setTimeout(() => {
                          let mainNode = nodes.find(n => n.id === nodeId);
                          if (!mainNode) {
                            mainNode = nodes.find(n => n.label === nodeName && isCallable(n));
                          }
                          if (mainNode) {
                            setSelected(mainNode);
                            // It may have been selected already
                            setCameraFocusSignal(k => k + 1);
                          } else {
                            console.warn("Node not found in main graph:", nodeId, nodeName);
                          }
                        }, 150);
                      }}
                      style={{ ...styles.btnSecondary, flex: '1 1 auto' }}
                    >
                      View in Main Graph →
                    </button>
                    <button
                      onClick={() => {
                        // A selection in another file would close the call graph
                        const mainNode = nodes.find(n => n.id === inspectorNode.id);
                        setSelected(mainNode || null);

                        setInspectorNode(null);
                        fetchCallersGraph(inspectorNode, callPerspective);
                      }}
                      style={{ ...styles.btnPrimary, flex: '1 1 auto' }}
                    >
                      Pivot to this Node ⚡
                    </button>
                  </div>
                  <div style={styles.inspectorCodeHeader}>SOURCE CODE</div>
                  <pre style={styles.inspectorCode}>
                    <code>{inspectorNode.code || '// No code available'}</code>
                  </pre>
                </div>
              )}
            </>
          )}
        </div>
        
        <BottomDock 
          dockOpen={dockOpen}
          setDockOpen={setDockOpen}
          dockHeight={dockHeight}
          dockTab={dockTab}
          setDockTab={setDockTab}
          openDocument={openDocument}
          setOpenDocument={setOpenDocument}
          chatMessages={chatMessages}
          setChatMessages={setChatMessages}
          chatInput={chatInput}
          setChatInput={setChatInput}
          chatLoading={chatLoading}
          sendChatMessage={sendChatMessage}
          onSelectNode={onChainSelect}
          onRegenerate={regenerateAnswer}
          onToggleDetail={toggleAnswerDetail}
          ollamaNotice={ollamaNotice}
          onStartOllama={startOllamaAndAnswer}
          onDismissOllamaNotice={() => setOllamaNotice(null)}
          chatContextNode={chatContextNode}
          setChatContextNode={setChatContextNode}
          selected={selected}
          startDockResize={startDockResize}
        />
        </div>
      </div>
    </div>
  );
}

const styles = {

  canvas: {
    position: 'absolute',
    top: 0,
    left: 0,
    width: '100%',
    height: '100%'
  },

  btnPrimary: {
    whiteSpace: 'nowrap',
    background: 'var(--accent-primary)',
    border: '1px solid transparent',
    color: 'var(--bg-primary)',
    padding: 'var(--space-sm) var(--space-lg)',
    fontSize: '12px',
    fontWeight: 600,
    fontFamily: 'var(--font-mono)',
    cursor: 'pointer',
    transition: 'background var(--transition-fast)',
    letterSpacing: '0.02em'
  },

  btnSecondary: {
    whiteSpace: 'nowrap',
    background: 'transparent',
    border: `1px solid var(--border-default)`,
    color: 'var(--text-secondary)',
    padding: 'var(--space-sm) var(--space-lg)',
    fontSize: '12px',
    fontFamily: 'var(--font-mono)',
    cursor: 'pointer',
    transition: 'all var(--transition-fast)'
  },

  btnTertiary: {
    background: 'transparent',
    border: `1px solid var(--border-default)`,
    color: 'var(--text-tertiary)',
    padding: 'var(--space-sm) var(--space-md)',
    fontSize: '11px',
    fontFamily: 'var(--font-mono)',
    cursor: 'pointer',
    transition: 'all var(--transition-fast)',
    marginTop: 'var(--space-sm)',
    width: '100%',
    textAlign: 'left'
  },

  inspector: {
    position: 'absolute',
    top: 0,
    right: 0,
    width: '360px',
    height: '100%',
    background: 'var(--bg-tertiary)',
    borderLeft: `1px solid var(--border-default)`,
    zIndex: 500,
    display: 'flex',
    flexDirection: 'column',
    animation: 'slideInRight 0.25s ease'
  },

  inspectorHeader: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    padding: 'var(--space-lg)',
    borderBottom: `1px solid var(--border-subtle)`
  },

  inspectorTitle: {
    fontSize: '10px',
    color: 'var(--text-tertiary)',
    letterSpacing: '0.1em',
    fontWeight: 600,
    textTransform: 'uppercase'
  },

  inspectorClose: {
    background: 'none',
    border: 'none',
    color: 'var(--text-tertiary)',
    fontSize: '18px',
    cursor: 'pointer',
    padding: 'var(--space-xs)',
    transition: 'color var(--transition-fast)'
  },

  inspectorBody: {
    flex: 1,
    overflowY: 'auto',
    padding: 'var(--space-lg)'
  },

  inspectorSection: {
    marginBottom: 'var(--space-xl)'
  },

  inspectorLabel: {
    fontSize: '10px',
    color: 'var(--text-tertiary)',
    letterSpacing: '0.1em',
    marginBottom: 'var(--space-sm)',
    fontWeight: 600,
    textTransform: 'uppercase'
  },

  inspectorValue: {
    fontSize: '14px',
    color: 'var(--text-primary)',
    lineHeight: 1.6
  },

  inspectorDetails: {
    fontSize: '13px',
    color: 'var(--text-secondary)',
    lineHeight: 1.7,
  },

  callersControls: {
    position: 'absolute',
    top: 'var(--space-lg)',
    left: 'var(--space-lg)',
    zIndex: 100,
    display: 'flex',
    gap: 'var(--space-md)',
    alignItems: 'center',
    flexWrap: 'wrap',
    background: 'var(--bg-tertiary)',
    padding: 'var(--space-md)',
    border: '1px solid var(--border-emphasis)',
    backdropFilter: 'blur(10px)'
  },

  depthControl: {
    display: 'flex',
    alignItems: 'center',
    gap: 'var(--space-sm)',
    fontSize: '11px',
    color: 'var(--text-secondary)'
  },

  depthInput: {
    background: 'var(--bg-secondary)',
    border: '1px solid var(--border-default)',
    color: 'var(--text-primary)',
    padding: 'var(--space-xs) var(--space-sm)',
    fontSize: '11px',
    width: '40px',
    fontFamily: 'var(--font-mono)'
  },

  overlay: {
    position: 'fixed',  // over the whole window, not just the graph
    inset: 0,
    background: 'rgba(10, 10, 11, 0.92)',
    zIndex: 5000,
    display: 'flex',
    justifyContent: 'center',
    alignItems: 'center',
    animation: 'fadeIn 0.2s ease'
  },

  modal: {
    width: '640px',
    maxHeight: '80vh',
    background: 'var(--bg-secondary)',
    border: `1px solid var(--border-emphasis)`,
    overflow: 'hidden',
    display: 'flex',
    flexDirection: 'column'
  },

  modalHeader: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    padding: 'var(--space-xl)',
    borderBottom: `1px solid var(--border-subtle)`
  },

  modalTitle: {
    fontSize: '10px',
    color: 'var(--accent-primary)',
    letterSpacing: '0.15em',
    fontWeight: 600,
    textTransform: 'uppercase'
  },

  closeBtn: {
    background: 'none',
    border: 'none',
    color: 'var(--text-tertiary)',
    fontSize: '16px',
    cursor: 'pointer',
    padding: 'var(--space-xs)',
    transition: 'color var(--transition-fast)'
  },

  modalBody: {
    padding: 'var(--space-xl)',
    overflowY: 'auto',
    flex: 1
  },

  formGroup: {
    marginBottom: 'var(--space-xl)'
  },

  label: {
    display: 'block',
    fontSize: '10px',
    color: 'var(--text-tertiary)',
    letterSpacing: '0.1em',
    marginBottom: 'var(--space-sm)',
    fontWeight: 600,
    textTransform: 'uppercase'
  },

  settingsInput: {
    width: '100%',
    background: 'var(--bg-tertiary)',
    border: `1px solid var(--border-default)`,
    color: 'var(--text-primary)',
    padding: 'var(--space-md)',
    fontSize: '13px',
    fontFamily: 'var(--font-mono)',
    outline: 'none',
    transition: 'border-color var(--transition-fast)',
    boxSizing: 'border-box'
  },

  aboutText: {
    fontSize: '13px',
    color: 'var(--text-secondary)',
    lineHeight: 1.8,
    margin: 0
  },

  aboutSection: {
    fontSize: '10px',
    color: 'var(--accent-primary)',
    letterSpacing: '0.1em',
    fontWeight: 600,
    textTransform: 'uppercase',
    display: 'inline-block',
    marginTop: 'var(--space-md)'
  },

  // Inspector of the call graph
  inspectorPanel: {
    position: 'absolute',
    top: 0,
    right: 0,
    width: CALL_PANEL_WIDTH,
    height: '100%',
    background: 'var(--bg-tertiary)',
    borderLeft: `1px solid var(--border-default)`,
    zIndex: 600,
    display: 'flex',
    flexDirection: 'column',
    overflow: 'hidden'
  },

  inspectorPanelHeader: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    padding: 'var(--space-md) var(--space-lg)',
    borderBottom: `1px solid var(--border-subtle)`,
    background: 'var(--bg-secondary)'
  },

  inspectorPanelTitle: {
    fontSize: '14px',
    color: 'var(--text-primary)',
    fontWeight: 600
  },

  inspectorCloseBtn: {
    background: 'none',
    border: 'none',
    color: 'var(--text-tertiary)',
    fontSize: '20px',
    cursor: 'pointer',
    padding: '0 var(--space-xs)',
    lineHeight: 1
  },

  inspectorMeta: {
    padding: 'var(--space-md) var(--space-lg)',
    borderBottom: `1px solid var(--border-subtle)`,
    display: 'flex',
    flexWrap: 'wrap',
    gap: 'var(--space-md)'
  },

  inspectorMetaItem: {
    fontSize: '11px',
    color: 'var(--text-tertiary)'
  },

  inspectorActions: {
    padding: 'var(--space-lg)',
    display: 'flex',
    flexWrap: 'wrap',
    gap: 'var(--space-md)',
    borderBottom: `1px solid var(--border-subtle)`
  },

  inspectorCodeHeader: {
    fontSize: '10px',
    color: 'var(--text-tertiary)',
    letterSpacing: '0.1em',
    fontWeight: 600,
    padding: 'var(--space-md) var(--space-lg)',
    borderBottom: `1px solid var(--border-subtle)`
  },

  inspectorCode: {
    flex: 1,
    overflow: 'auto',
    margin: 0,
    padding: 'var(--space-lg)',
    fontSize: '12px',
    lineHeight: 1.6,
    color: 'var(--text-secondary)',
    background: 'var(--bg-primary)',
    fontFamily: 'var(--font-mono)',
    whiteSpace: 'pre-wrap',
    wordBreak: 'break-word'
  },

  hiddenIndicator: {
    position: 'absolute',
    bottom: 'var(--space-lg)',
    left: '50%',
    transform: 'translateX(-50%)',
    background: 'rgba(255, 193, 7, 0.15)',
    border: '1px solid rgba(255, 193, 7, 0.3)',
    color: '#ffc107',
    padding: 'var(--space-sm) var(--space-lg)',
    fontSize: '11px',
    fontFamily: 'var(--font-mono)',
    display: 'flex',
    alignItems: 'center',
    gap: 'var(--space-md)',
    zIndex: 100
  },

};