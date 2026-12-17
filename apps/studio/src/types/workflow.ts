import type { Edge, Node } from '@xyflow/react'

export type NodeKind = 'input' | 'anonymize' | 'model' | 'guardrail' | 'tool' | 'output'

export type NodeStatus = 'idle' | 'running' | 'success' | 'error'

export interface WorkflowNodeData extends Record<string, unknown> {
  label: string
  kind: NodeKind
  description: string
  status: NodeStatus
  model?: string
  latencyMs?: number
  tokens?: number
}

export type WorkflowNode = Node<WorkflowNodeData, 'workflow'>

export type WorkflowEdge = Edge
