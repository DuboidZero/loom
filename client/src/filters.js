/**
 * Filters for the call graph. The graph itself is never changed: applyFilters()
 * returns the part of it to show.
 *
 * An SCC (strongly connected component) is a group of functions that call each
 * other in a circle. The interface calls it a cycle.
 */

/** The nodes of every cycle, as a Map from `sccId` to nodes. */
export function groupByScc(nodes) {
    const groups = new Map();
    nodes.forEach(node => {
        if (node.inCycle && node.sccId != null) {
            if (!groups.has(node.sccId)) {
                groups.set(node.sccId, []);
            }
            groups.get(node.sccId).push(node);
        }
    });
    return groups;
}

/** Short text that is always the same for the same members, in any order. */
function hashMemberIds(members) {
    const sorted = members.map(m => m.id).sort().join('|');
    let hash = 0;
    for (let i = 0; i < sorted.length; i++) {
        const char = sorted.charCodeAt(i);
        hash = ((hash << 5) - hash) + char;
        hash = hash & hash;
    }
    return Math.abs(hash).toString(36);
}

/** The single node that is shown in place of a collapsed cycle. */
export function createSccSummaryNode(sccId, members) {
    const stableId = `scc-summary:${hashMemberIds(members)}`;

    return {
        id: stableId,
        type: 'scc-summary',
        name: `♻ Cycle (${members.length})`,
        memberCount: members.length,
        memberNames: members.slice(0, 5).map(m => m.name),
        memberIds: members.map(m => m.id),
        sccId: sccId,
        depth: Math.min(...members.map(m => m.depth)),
        expandable: true,
        originalIds: new Set(members.map(m => m.id)),
        fileId: members[0]?.fileId || ''
    };
}

/**
 * Connects edges of collapsed cycles to their summary node, without duplicates
 * and without edges from a summary node to itself.
 */
function remapEdgesToSummaryNodes(edges, nodes) {
    const idToSummary = new Map();
    nodes.forEach(n => {
        if (n.type === 'scc-summary' && n.originalIds) {
            n.originalIds.forEach(origId => {
                idToSummary.set(origId, n.id);
            });
        }
    });

    if (idToSummary.size === 0) return edges;

    let remapped = edges.map(edge => ({
        ...edge,
        caller: idToSummary.get(edge.caller) || edge.caller,
        callee: idToSummary.get(edge.callee) || edge.callee
    }));

    const seen = new Set();
    remapped = remapped.filter(e => {
        const key = `${e.caller}→${e.callee}`;
        if (seen.has(key)) return false;
        seen.add(key);
        return true;
    });

    remapped = remapped.filter(e => e.caller !== e.callee);

    return remapped;
}

/**
 * Applies the filters to a call graph from the backend.
 *
 * `filterState` holds:
 * - `cycleMode`: 'show' (one node for each cycle until it is expanded),
 *   'collapse' (a summary node for each large cycle), 'hide' or 'only'
 * - `maxSccSize`: cycles with more members than this are large
 * - `maxDepth`: how many calls away from the center to show
 * - `expandedSCCs`: Set of the `sccId`s that the user expanded
 *
 * Returns { nodes, edges, hiddenStats }, the last with the number of hidden
 * nodes and cycles.
 */
export function applyFilters(truthNodes, truthEdges, filterState) {
    let nodes = [...truthNodes];
    let edges = [...truthEdges];
    const hiddenStats = { nodes: 0, sccs: 0, utility: 0 };

    const sccGroups = groupByScc(nodes);

    switch (filterState.cycleMode) {
        case 'hide':
            const cycleNodeIds = new Set(
                nodes.filter(n => n.inCycle).map(n => n.id)
            );
            hiddenStats.sccs = sccGroups.size;
            hiddenStats.nodes += cycleNodeIds.size;
            nodes = nodes.filter(n => !n.inCycle);
            break;

        case 'collapse':
            sccGroups.forEach((members, sccId) => {
                const shouldCollapse =
                    members.length > filterState.maxSccSize &&
                    !filterState.expandedSCCs.has(sccId);

                if (shouldCollapse) {
                    const memberIds = new Set(members.map(m => m.id));
                    nodes = nodes.filter(n => !memberIds.has(n.id));
                    nodes.push(createSccSummaryNode(sccId, members));
                    hiddenStats.sccs++;
                    hiddenStats.nodes += members.length;
                }
            });
            break;

        case 'only':
            hiddenStats.nodes = nodes.filter(n => !n.inCycle).length;
            nodes = nodes.filter(n => n.inCycle);
            break;

        case 'show':
        default:
            sccGroups.forEach((members, sccId) => {
                if (!filterState.expandedSCCs.has(sccId)) {
                    const memberIds = new Set(members.map(m => m.id));
                    nodes = nodes.filter(n =>
                        !memberIds.has(n.id) || n.sccInfo?.isRepresentative === true
                    );
                }
            });
            break;
    }

    if (filterState.maxDepth != null && filterState.maxDepth > 0) {
        const depthFiltered = nodes.filter(n => n.depth > filterState.maxDepth);
        hiddenStats.nodes += depthFiltered.length;
        nodes = nodes.filter(n => n.depth <= filterState.maxDepth);
    }

    const visibleIds = new Set(nodes.map(n => n.id));
    edges = edges.filter(
        e => visibleIds.has(e.caller) && visibleIds.has(e.callee)
    );

    edges = remapEdgesToSummaryNodes(edges, nodes);

    return { nodes, edges, hiddenStats };
}

export const DEFAULT_FILTER_STATE = {
    cycleMode: 'show',
    maxSccSize: 5,
    maxDepth: 10,
    expandedSCCs: new Set()
};

/** Ready-made filter settings. Not offered in the interface yet. */
export const FILTER_PRESETS = {
    readable: {
        cycleMode: 'collapse',
        hideUtility: true,
        maxSccSize: 5,
        maxDepth: 10
    },
    full: {
        cycleMode: 'show',
        hideUtility: false,
        maxSccSize: Infinity,
        maxDepth: Infinity
    },
    cyclesOnly: {
        cycleMode: 'only',
        hideUtility: false,
        maxSccSize: Infinity,
        maxDepth: Infinity
    },
    minimal: {
        cycleMode: 'hide',
        hideUtility: true,
        maxSccSize: 3,
        maxDepth: 5
    }
};
