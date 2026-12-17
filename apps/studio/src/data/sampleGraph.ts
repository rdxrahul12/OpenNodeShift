import type { WorkflowEdge, WorkflowNode } from '@/types/workflow'

export const NODE_WIDTH = 248
export const NODE_HEIGHT = 124

export const SAMPLE_NODES: WorkflowNode[] = [
  {
    id: 'n-input',
    type: 'workflow',
    position: { x: 40, y: 80 },
    data: {
      label: 'Chat input',
      kind: 'input',
      description: 'User prompt from web chat or API',
      status: 'idle',
    },
  },
  {
    id: 'n-anonymize',
    type: 'workflow',
    position: { x: 360, y: 80 },
    data: {
      label: 'Detect PII',
      kind: 'anonymize',
      description: 'Mask personal data with placeholders',
      status: 'idle',
    },
  },
  {
    id: 'n-guardrail',
    type: 'workflow',
    position: { x: 680, y: 20 },
    data: {
      label: 'Policy probes',
      kind: 'guardrail',
      description: 'Check policy rules before egress',
      status: 'idle',
    },
  },
  {
    id: 'n-model',
    type: 'workflow',
    position: { x: 680, y: 170 },
    data: {
      label: 'Model call',
      kind: 'model',
      description: 'Send masked prompt to the model',
      status: 'idle',
      model: 'auto',
    },
  },
  {
    id: 'n-output',
    type: 'workflow',
    position: { x: 1000, y: 120 },
    data: {
      label: 'Restore reply',
      kind: 'output',
      description: 'Restore real values and write audit row',
      status: 'idle',
    },
  },
]

export const SAMPLE_EDGES: WorkflowEdge[] = [
  { id: 'e1', source: 'n-input', target: 'n-anonymize', type: 'smoothstep' },
  { id: 'e2', source: 'n-anonymize', target: 'n-guardrail', type: 'smoothstep' },
  { id: 'e3', source: 'n-anonymize', target: 'n-model', type: 'smoothstep' },
  { id: 'e4', source: 'n-guardrail', target: 'n-output', type: 'smoothstep' },
  { id: 'e5', source: 'n-model', target: 'n-output', type: 'smoothstep' },
]
