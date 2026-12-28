import { useState } from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import Sidebar from './Sidebar';
import * as graphData from './graphData';
import { HIDDEN_BY_DEFAULT } from './nodeTypes';

const node = (id, type, label, parent) => ({ id, type, label, parent });
const nodes = [
  node('file:a.py', 'file', 'a.py'),
  node('class:a.py:A', 'class', 'A', 'file:a.py'),
  node('method:a.py:A.save', 'method', 'save', 'class:a.py:A'),
  node('class:a.py:B', 'class', 'B', 'file:a.py'),
  node('method:a.py:B.save', 'method', 'save', 'class:a.py:B'),
  node('constant:a.py:LIMIT', 'constant', 'LIMIT', 'file:a.py'),
];

function Harness({ onSelect = () => {} }) {
  const [langs, setLangs] = useState(new Set());
  const [types, setTypes] = useState(new Set(HIDDEN_BY_DEFAULT));
  const [lines, setLines] = useState(true);
  return <Sidebar showRelationships={lines} onShowRelationshipsChange={setLines} nodes={nodes} onNodeSelect={onSelect} hiddenLangs={langs} onHiddenLangsChange={setLangs}
    hiddenTypes={types} onHiddenTypesChange={setTypes} />;
}

test('methods nest under their own class', () => {
  const onSelect = jest.fn();
  render(<Harness onSelect={onSelect} />);
  fireEvent.click(screen.getByText('a.py'));
  expect(screen.queryByText('save')).toBeNull();
  fireEvent.click(screen.getByText('B'));
  fireEvent.click(screen.getByText('save'));
  expect(onSelect).toHaveBeenLastCalledWith(nodes[4]);
});

test('constants stay hidden until their box is ticked, and only present types are listed', () => {
  render(<Harness />);
  fireEvent.click(screen.getByText('a.py'));
  expect(screen.queryByText('LIMIT')).toBeNull();
  fireEvent.click(screen.getByTitle('Filter'));
  expect(screen.queryByText('MACROS')).toBeNull();
  const box = screen.getByLabelText('CONSTANTS');
  expect(box).not.toBeChecked();
  fireEvent.click(box);
  expect(screen.getByText('LIMIT')).toBeInTheDocument();
});

test('search finds nested symbols', () => {
  render(<Harness />);
  fireEvent.change(screen.getByPlaceholderText('Search'), { target: { value: 'SAVE' } });
  expect(screen.getByText('a.py')).toBeInTheDocument();
  fireEvent.change(screen.getByPlaceholderText('Search'), { target: { value: 'nothing' } });
  expect(screen.queryByText('a.py')).toBeNull();
});

test('relationships can be turned off and count as a filter', () => {
  const { container } = render(<Harness />);
  fireEvent.click(screen.getByTitle('Filter'));
  const badge = () => container.querySelector('.sidebar-filter-badge').textContent;
  expect(screen.getByLabelText('RELATIONSHIPS')).toBeChecked();
  expect(badge()).toBe('1'); // constants start hidden
  fireEvent.click(screen.getByLabelText('RELATIONSHIPS'));
  expect(screen.getByLabelText('RELATIONSHIPS')).not.toBeChecked();
  expect(badge()).toBe('2');
});

test('selecting renders only the files it concerns', () => {
  const many = Array.from({ length: 50 }, (_, i) => node(`file:f${i}.py`, 'file', `f${i}.py`));
  const props = { nodes: many, onNodeSelect: () => {}, hiddenLangs: new Set(), hiddenTypes: new Set() };
  const { rerender } = render(<Sidebar {...props} selectedNodeId="file:f1.py" />);
  const rows = jest.spyOn(graphData, 'visibleChildren'); // called once by every row that renders
  rerender(<Sidebar {...props} selectedNodeId="file:f2.py" />);
  expect(rows).toHaveBeenCalledTimes(2);
  expect(screen.getByText('f2.py').parentElement).toHaveClass('tree-row--active');
  expect(screen.getByText('f1.py').parentElement).not.toHaveClass('tree-row--active');
  rows.mockRestore();
});

test('says what a scan left out, and offers to show it', () => {
  const onToggle = jest.fn();
  const props = { nodes, onNodeSelect: () => {}, hiddenLangs: new Set(), hiddenTypes: new Set(), onToggleIgnored: onToggle };
  const { rerender } = render(<Sidebar {...props} skipped={{ count: 0, paths: [] }} />);
  expect(screen.queryByText('Show all')).toBeNull();

  const packed = { ...node('file:lib.min.js', 'file', 'lib.min.js'), minified: true };
  rerender(<Sidebar {...props} nodes={[...nodes, packed]} skipped={{ count: 3, paths: ['dist2/', 'b.py'] }} />);
  const button = screen.getByText(/4 left out/);
  expect(button.title).toBe(
    'Ignored by Git:\ndist2/\nb.py\nand 1 more\n\nMinified, so shown without symbols:\nlib.min.js');
  fireEvent.click(button);
  expect(onToggle).toHaveBeenCalled();

  rerender(<Sidebar {...props} includeIgnored />);
  expect(screen.getByText('Hide ignored')).toBeInTheDocument();
});
