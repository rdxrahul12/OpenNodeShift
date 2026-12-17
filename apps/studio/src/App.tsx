import { useCallback, useState } from 'react'
import {
  addEdge,
  Background,
  BackgroundVariant,
  Controls,
  MiniMap,
  ReactFlow,
  ReactFlowProvider,
  useEdgesState,
  useNodesState,
  useReactFlow,
  type Connection,
  type NodeMouseHandler,
} from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { toast, Toaster } from 'sonner'
import { Inspector } from '@/components/workflow/Inspector'
import { Toolbar } from '@/components/workflow/Toolbar'
import { WorkflowNodeView } from '@/components/workflow/nodes/WorkflowNode'
import { SAMPLE_EDGES, SAMPLE_NODES } from '@/data/sampleGraph'
import { layoutGraph } from '@/lib/layout'
import type { WorkflowNode, WorkflowNodeData } from '@/types/workflow'

const nodeTypes = { workflow: WorkflowNodeView }

function Studio() {
  const [nodes, setNodes, onNodesChange] = useNodesState<WorkflowNode>(SAMPLE_NODES)
  const [edges, setEdges, onEdgesChange] = useEdgesState(SAMPLE_EDGES)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [running, setRunning] = useState(false)
  const { fitView } = useReactFlow()

  const selectedNode = nodes.find((n) => n.id === selectedId) ?? null

  const onConnect = useCallback(
    (connection: Connection) =>
      setEdges((eds) => addEdge({ ...connection, type: 'smoothstep' }, eds)),
    [setEdges],
  )

  const updateNode = useCallback(
    (id: string, patch: Partial<WorkflowNodeData>) => {
      setNodes((nds) =>
        nds.map((n) => (n.id === id ? { ...n, data: { ...n.data, ...patch } } : n)),
      )
    },
    [setNodes],
  )

  const handleAutoLayout = useCallback(async () => {
    try {
      const laidOut = await layoutGraph(nodes, edges)
      setNodes(laidOut)
      window.requestAnimationFrame(() => {
        void fitView({ padding: 0.2, duration: 300 })
      })
      toast.success('Auto layout applied')
    } catch {
      toast.error('Auto layout failed')
    }
  }, [nodes, edges, setNodes, fitView])

  const handleRun = useCallback(() => {
    if (running) return
    setRunning(true)
    setNodes((nds) =>
      nds.map((n) => ({
        ...n,
        data: { ...n.data, status: 'running', latencyMs: undefined, tokens: undefined },
      })),
    )
    nodes.forEach((node, index) => {
      window.setTimeout(() => {
        setNodes((nds) =>
          nds.map((n) =>
            n.id === node.id
              ? {
                  ...n,
                  data: {
                    ...n.data,
                    status: 'success',
                    latencyMs: 40 + Math.round(Math.random() * 180),
                    tokens: 120 + Math.round(Math.random() * 900),
                  },
                }
              : n,
          ),
        )
        if (index === nodes.length - 1) {
          setRunning(false)
          toast.success('Workflow run finished', {
            description: `${nodes.length} nodes completed`,
          })
        }
      }, 420 * (index + 1))
    })
  }, [nodes, running, setNodes])

  const handleExport = useCallback(() => {
    const payload = {
      version: 1,
      nodes: nodes.map(({ id, type, position, data }) => ({ id, type, position, data })),
      edges: edges.map(({ id, source, target, type }) => ({ id, source, target, type })),
    }
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = 'opennodeshift-workflow.json'
    link.click()
    URL.revokeObjectURL(url)
    toast.success('Workflow JSON exported')
  }, [nodes, edges])

  const handleNodeClick: NodeMouseHandler<WorkflowNode> = useCallback((_event, node) => {
    setSelectedId(node.id)
  }, [])

  return (
    <div className="relative h-screen w-full overflow-hidden bg-zinc-950 text-zinc-200">
      <ReactFlow
        nodes={nodes}
        edges={edges}
        nodeTypes={nodeTypes}
        onNodesChange={onNodesChange}
        onEdgesChange={onEdgesChange}
        onConnect={onConnect}
        onNodeClick={handleNodeClick}
        onPaneClick={() => setSelectedId(null)}
        fitView
        proOptions={{ hideAttribution: true }}
      >
        <Background variant={BackgroundVariant.Dots} gap={20} size={1} color="#27272a" />
        <MiniMap
          pannable
          zoomable
          className="!rounded-lg !border !border-zinc-800"
          nodeColor="#3f3f46"
          maskColor="rgba(9, 9, 11, 0.7)"
        />
        <Controls showInteractive={false} className="!rounded-lg !border !border-zinc-800" />
      </ReactFlow>

      <Toolbar
        running={running}
        onAutoLayout={() => void handleAutoLayout()}
        onRun={handleRun}
        onExport={handleExport}
      />

      <Inspector
        node={selectedNode}
        onClose={() => setSelectedId(null)}
        onUpdate={updateNode}
      />

      <div className="pointer-events-none absolute bottom-4 left-1/2 z-10 -translate-x-1/2 font-mono text-[11px] text-zinc-600">
        Drag to pan · Scroll to zoom · Click a node to inspect
      </div>

      <Toaster theme="dark" position="bottom-right" />
    </div>
  )
}

export default function App() {
  return (
    <ReactFlowProvider>
      <Studio />
    </ReactFlowProvider>
  )
}
