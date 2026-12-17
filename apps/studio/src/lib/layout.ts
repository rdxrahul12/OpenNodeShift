import ELK from 'elkjs/lib/elk.bundled.js'
import { NODE_HEIGHT, NODE_WIDTH } from '@/data/sampleGraph'
import type { WorkflowEdge, WorkflowNode } from '@/types/workflow'

const elk = new ELK()

export async function layoutGraph(
  nodes: WorkflowNode[],
  edges: WorkflowEdge[],
): Promise<WorkflowNode[]> {
  const graph = await elk.layout({
    id: 'root',
    layoutOptions: {
      'elk.algorithm': 'layered',
      'elk.direction': 'RIGHT',
      'elk.spacing.nodeNode': '48',
      'elk.layered.spacing.nodeNodeBetweenLayers': '96',
    },
    children: nodes.map((n) => ({ id: n.id, width: NODE_WIDTH, height: NODE_HEIGHT })),
    edges: edges.map((e) => ({ id: e.id, sources: [e.source], targets: [e.target] })),
  })
  const positions = new Map(
    (graph.children ?? []).map((c) => [c.id, { x: c.x ?? 0, y: c.y ?? 0 }] as const),
  )
  return nodes.map((n) => ({ ...n, position: positions.get(n.id) ?? n.position }))
}
