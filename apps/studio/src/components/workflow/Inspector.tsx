import NumberFlow from '@number-flow/react'
import { AnimatePresence, motion } from 'motion/react'
import { X } from 'lucide-react'
import { Button } from '@/components/ui/button'
import type { WorkflowNode, WorkflowNodeData } from '@/types/workflow'

interface InspectorProps {
  node: WorkflowNode | null
  onClose: () => void
  onUpdate: (id: string, patch: Partial<WorkflowNodeData>) => void
}

const SPRING = { type: 'spring' as const, stiffness: 400, damping: 30 }

export function Inspector({ node, onClose, onUpdate }: InspectorProps) {
  return (
    <AnimatePresence>
      {node && (
        <motion.aside
          key="inspector"
          initial={{ x: 320, opacity: 0 }}
          animate={{ x: 0, opacity: 1 }}
          exit={{ x: 320, opacity: 0 }}
          transition={SPRING}
          className="absolute top-0 right-0 z-20 flex h-full w-[320px] flex-col border-l border-zinc-800 bg-zinc-900/95 backdrop-blur"
        >
          <div className="flex items-center justify-between border-b border-zinc-800 px-4 py-3">
            <div>
              <div className="font-mono text-[10px] tracking-wider text-zinc-500">NODE INSPECTOR</div>
              <div className="font-mono text-xs text-zinc-400">{node.id}</div>
            </div>
            <Button variant="ghost" size="icon" onClick={onClose} aria-label="Close inspector">
              <X size={15} strokeWidth={1.5} />
            </Button>
          </div>

          <div className="flex-1 space-y-4 overflow-y-auto px-4 py-4">
            <label className="block space-y-1.5">
              <span className="text-xs font-medium text-zinc-400">Label</span>
              <input
                value={node.data.label}
                onChange={(e) => onUpdate(node.id, { label: e.target.value })}
                className="w-full rounded-md border border-zinc-800 bg-zinc-950 px-2.5 py-1.5 text-sm text-zinc-100 outline-none focus:border-emerald-500/50"
              />
            </label>

            <label className="block space-y-1.5">
              <span className="text-xs font-medium text-zinc-400">Description</span>
              <textarea
                rows={3}
                value={node.data.description}
                onChange={(e) => onUpdate(node.id, { description: e.target.value })}
                className="w-full resize-none rounded-md border border-zinc-800 bg-zinc-950 px-2.5 py-1.5 text-sm text-zinc-100 outline-none focus:border-emerald-500/50"
              />
            </label>

            <div className="space-y-1.5">
              <span className="text-xs font-medium text-zinc-400">Kind</span>
              <div className="rounded-md border border-zinc-800 bg-zinc-950 px-2.5 py-1.5 font-mono text-xs uppercase text-zinc-300">
                {node.data.kind}
              </div>
            </div>

            {node.data.kind === 'model' && (
              <label className="block space-y-1.5">
                <span className="text-xs font-medium text-zinc-400">Model</span>
                <select
                  value={node.data.model ?? 'auto'}
                  onChange={(e) => onUpdate(node.id, { model: e.target.value })}
                  className="w-full rounded-md border border-zinc-800 bg-zinc-950 px-2.5 py-1.5 font-mono text-xs text-zinc-100 outline-none focus:border-emerald-500/50"
                >
                  <option value="auto">auto</option>
                  <option value="opend-echo">opend-echo</option>
                </select>
              </label>
            )}

            <div className="space-y-2 rounded-lg border border-zinc-800 bg-zinc-950/60 p-3">
              <div className="font-mono text-[10px] tracking-wider text-zinc-500">EXECUTION</div>
              <div className="flex items-center justify-between text-xs text-zinc-400">
                <span>Status</span>
                <span className="font-mono uppercase text-zinc-200">{node.data.status}</span>
              </div>
              <div className="flex items-center justify-between text-xs text-zinc-400">
                <span>Latency</span>
                <span className="inline-flex items-center gap-1 font-mono tabular-nums text-zinc-200">
                  <NumberFlow value={Math.round(node.data.latencyMs ?? 0)} />
                  <span>ms</span>
                </span>
              </div>
              <div className="flex items-center justify-between text-xs text-zinc-400">
                <span>Tokens</span>
                <span className="inline-flex items-center gap-1 font-mono tabular-nums text-zinc-200">
                  <NumberFlow value={node.data.tokens ?? 0} />
                  <span>tok</span>
                </span>
              </div>
            </div>
          </div>
        </motion.aside>
      )}
    </AnimatePresence>
  )
}
