/**
 * Draws the main graph when it has too many nodes to be drawn one by one. Every
 * object costs processor time in every frame, so all spheres are one object here,
 * and all lines of a kind another. Names appear close to the camera only.
 */
import React, { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { useFrame, useThree } from '@react-three/fiber';
import { Billboard, Line } from '@react-three/drei';
import { Color, Matrix4, Vector3 } from 'three';
import Label from './Label';
import { nodeColorOf } from './nodeTypes';

const MAX_LABELS = 80;
const SMALLEST_LABEL = 5; // pixels; smaller text cannot be read
const FONT_SIZE = 0.8;

export const radiusOf = (node) => node.type === 'root' ? 3.5 : node.type === 'file' ? 2.2 : 0.8;

/** Lets every sphere glow in its own color. By default they share one glow. */
function glowInOwnColor(shader) {
  shader.fragmentShader = shader.fragmentShader.replace(
    '#include <emissivemap_fragment>',
    '#include <emissivemap_fragment>\n  totalEmissiveRadiance *= vColor.rgb;'
  );
}

function Spheres({ nodes, positions, selected, onNodeClick, onHover }) {
  const mesh = useRef();
  const invalidate = useThree(state => state.invalidate);

  useLayoutEffect(() => {
    const matrix = new Matrix4();
    nodes.forEach((node, i) => {
      const r = radiusOf(node);
      mesh.current.setMatrixAt(i, matrix.makeScale(r, r, r).setPosition(...positions[node.id]));
    });
    mesh.current.instanceMatrix.needsUpdate = true;
    mesh.current.computeBoundingSphere(); // clicks and culling go by this
    invalidate();
  }, [nodes, positions, invalidate]);

  useLayoutEffect(() => {
    const color = new Color();
    nodes.forEach((node, i) => {
      color.set(nodeColorOf(node, selected));
      if (selected?.id === node.id) color.multiplyScalar(2);
      mesh.current.setColorAt(i, color);
    });
    mesh.current.instanceColor.needsUpdate = true;
    invalidate();
  }, [nodes, selected, invalidate]);

  return (
    <instancedMesh
      ref={mesh}
      key={nodes.length} // the number of spheres is fixed once it exists
      args={[undefined, undefined, nodes.length]}
      onClick={(e) => onNodeClick(e, nodes[e.instanceId])}
      onPointerMove={(e) => { e.stopPropagation(); onHover(nodes[e.instanceId]); }}
      onPointerOut={() => onHover(null)}
    >
      <sphereGeometry args={[1, 20, 12]} />
      <meshStandardMaterial emissive="#ffffff" emissiveIntensity={1.5} onBeforeCompile={glowInOwnColor} />
    </instancedMesh>
  );
}

/** All lines of one kind. Each pair of points is a line of its own. */
function Lines({ links, positions, ...style }) {
  const points = useMemo(
    () => links.flatMap(l => [positions[l.source], positions[l.target]]),
    [links, positions]
  );
  return points.length > 0 && <Line segments points={points} transparent opacity={0.65} {...style} />;
}

/** Names of the nodes that are close enough to read, and of the one under the pointer. */
function Labels({ nodes, positions, labelScale, hovered }) {
  const [near, setNear] = useState([]);
  const lastCheck = useRef(0);
  const nextCheck = useRef(null);
  const size = useThree(state => state.size);
  const camera = useThree(state => state.camera);
  const invalidate = useThree(state => state.invalidate);
  const points = useMemo(() => nodes.map(n => new Vector3(...positions[n.id])), [nodes, positions]);

  // Checked again when the graph changes, although the camera may stand still
  useLayoutEffect(() => { lastCheck.current = 0; invalidate(); }, [points, invalidate]);

  useEffect(() => () => clearTimeout(nextCheck.current), []);

  const pixelsPerUnit = (distance) =>
    size.height / (2 * distance * Math.tan((camera.fov * Math.PI) / 360));

  useFrame(() => {
    const now = performance.now();
    if (now - lastCheck.current < 150) {
      // Look once more when the camera has stopped, since nothing is drawn then
      nextCheck.current ??= setTimeout(() => { nextCheck.current = null; invalidate(); }, 160);
      return;
    }
    lastCheck.current = now;
    const ahead = camera.getWorldDirection(new Vector3());
    const toNode = new Vector3();
    const readable = [];
    points.forEach((point, i) => {
      toNode.subVectors(point, camera.position);
      const distance = toNode.length();
      if (toNode.dot(ahead) > 0 && FONT_SIZE * labelScale * pixelsPerUnit(distance) >= SMALLEST_LABEL) {
        readable.push([distance, i]);
      }
    });
    const next = readable.sort((a, b) => a[0] - b[0]).slice(0, MAX_LABELS).map(([, i]) => i).sort((a, b) => a - b);
    if (next.join() !== near.join()) setNear(next);
  });

  const shown = near.map(i => nodes[i]).filter(Boolean);
  const label = (node, fontSize) => {
    const [x, y, z] = positions[node.id];
    return (
      <Billboard key={node.id} position={[x, y + radiusOf(node) + 1.8 * (fontSize / FONT_SIZE), z]}>
        <Label fontSize={fontSize} color="#e8e8ea">{node.label}</Label>
      </Billboard>
    );
  };
  // Readable from any distance
  const hoverSize = hovered && positions[hovered.id]
    && Math.max(FONT_SIZE * labelScale, 14 / pixelsPerUnit(camera.position.distanceTo(new Vector3(...positions[hovered.id]))));
  return (
    <>
      {shown.filter(n => n.id !== hovered?.id).map(n => label(n, FONT_SIZE * labelScale))}
      {hoverSize && label(hovered, hoverSize)}
    </>
  );
}

export default function LargeGraph({ view, labelScale, selected, selectedNodes, onNodeClick }) {
  const { positions } = view;
  const [hovered, setHovered] = useState(null);
  const nodes = useMemo(() => view.nodes.filter(n => positions[n.id]), [view, positions]);
  const [calls, structure] = useMemo(() => [
    view.links.filter(l => l.type === 'call'),
    view.links.filter(l => l.type !== 'call'),
  ], [view]);

  return (
    <>
      <Spheres nodes={nodes} positions={positions} selected={selected} onNodeClick={onNodeClick} onHover={setHovered} />
      {nodes.filter(n => selectedNodes.has(n.id)).map(n => (
        <Billboard key={n.id} position={positions[n.id]}>
          <mesh>
            <ringGeometry args={[radiusOf(n) * 1.3, radiusOf(n) * 1.5, 32]} />
            <meshBasicMaterial color="#00ffff" transparent opacity={0.8} />
          </mesh>
        </Billboard>
      ))}
      <Lines links={structure} positions={positions} color="#8a8a96" lineWidth={0.8} />
      <Lines links={calls} positions={positions} color="#a3ff5c" lineWidth={1.5} />
      <Labels nodes={nodes} positions={positions} labelScale={labelScale} hovered={hovered} />
    </>
  );
}
