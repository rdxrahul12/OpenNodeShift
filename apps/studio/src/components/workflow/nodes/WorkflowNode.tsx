import NumberFlow from '@number-flow/react'
import { Handle, Position, type NodeProps } from '@xyflow/react'
import {
  Bot,
  FileOutput,
  FileText,
  ShieldCheck,
  Sparkles,
  Wrench,
  type LucideIcon,
} from 'lucide-react'
import { cn } from '@/lib/utils'
import type { NodeKind, WorkflowNode } from '@/types/workflow'

const KIND_META: Record<
  NodeKind,
  { icon: LucideIcon; label: string; tint: string; hasTarget: boolean; hasSource: boolean }
> = {
  input: { icon: FileText, label: 'INPUT', tint: 'text-sky-300 bg-sky-500/10 border-sky-500/30', hasTarget: false, hasSource: true },
  anonymize: { icon: Sparkles, label: 'ANONYMIZE', tint: 'text-emerald-300 bg-emerald-500/10 border-emerald-500/30', hasTarget: true, hasSource: true },
  guardrail: { icon: ShieldCheck, label: 'GUARDRAIL', tint: 'text-amber-300 bg-amber-500/10 border-amber-500/30', hasTarget: true, hasSource: true },
  model: { icon: Bot, label: 'MODEL', tint: 'text-violet-300 bg-violet-500/10 border-violet-500/30', hasTarget: true, hasSource: true },
  tool: { icon: Wrench, label: 'TOOL', tint: 'text-rose-300 bg-rose-500/10 border-rose-500/30', hasTarget: true, hasSource: true },
  output: { icon: FileOutput, label: 'OUTPUT', tint: 'text-teal-300 bg-teal-500/10 border-teal-500/30', hasTarget: true, hasSource: false },
}

const STATUS_DOT: Record<string, string> = {
  idle: 'bg-zinc-600',
  running: 'bg-emerald-400 animate-pulse',
  success: 'bg-emerald-400',
  error: 'bg-red-400',
}

export function WorkflowNodeView({ data, selected }: NodeProps<WorkflowNode>) {
  const meta = KIND_META[data.kind]
  const Icon = meta.icon
  const running = data.status === 'running'

  return (
    <div
      className={cn(
        'relative w-[248px] rounded-xl border bg-zinc-900 text-left',
        'transition-colors duration-150',
        selected ? 'border-emerald-500/60' : 'border-zinc-800 hover:border-zinc-700',
        running && 'border-emerald-500/50',
      )}
    >
      {running && <div className="node-beam" aria-hidden="true" />}

      {meta.hasTarget && (
        <Handle
          type="target"
          position={Position.Left}
          className="!h-2.5 !w-2.5 !border-2 !border-zinc-950 !bg-emerald-400"
        />
      )}
      {meta.hasSource && (
        <Handle
          type="source"
          position={Position.Right}
          className="!h-2.5 !w-2.5 !border-2 !border-zinc-950 !bg-emerald-400"
        />
      )}

      <div className="flex items-center gap-2.5 border-b border-zinc-800 px-3 py-2.5">
        <span className={cn('flex h-7 w-7 items-center justify-center rounded-md border', meta.tint)}>
          <Icon size={15} strokeWidth={1.5} />
        </span>
        <div className="min-w-0 flex-1">
          <div className="font-mono text-[10px] tracking-wider text-zinc-500">{meta.label}</div>
          <div className="truncate text-sm font-medium text-zinc-100">{data.label}</div>
        </div>
        <span className={cn('h-1.5 w-1.5 shrink-0 rounded-full', STATUS_DOT[data.status])} />
      </div>

      <div className="px-3 py-2">
        <p className="text-xs leading-relaxed text-zinc-400">{data.description}</p>
        {data.kind === 'model' && data.model && (
          <div className="mt-2 inline-flex rounded border border-zinc-800 bg-zinc-950 px-1.5 py-0.5 font-mono text-[10px] text-zinc-400">
            {data.model}
          </div>
        )}
      </div>

      {(data.latencyMs !== undefined || data.tokens !== undefined) && (
        <div className="flex items-center gap-3 border-t border-zinc-800 px-3 py-1.5 font-mono text-[11px] tabular-nums text-zinc-500">
          {data.latencyMs !== undefined && (
            <span className="inline-flex items-center gap-1">
              <NumberFlow value={Math.round(data.latencyMs)} />
              <span>ms</span>
            </span>
          )}
          {data.tokens !== undefined && (
            <span className="inline-flex items-center gap-1">
              <NumberFlow value={data.tokens} />
              <span>tok</span>
            </span>
          )}
        </div>
      )}
    </div>
  )
}
