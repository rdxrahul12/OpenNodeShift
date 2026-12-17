import NumberFlow from '@number-flow/react'
import { useViewport } from '@xyflow/react'
import { Download, LayoutGrid, Play } from 'lucide-react'
import { Button } from '@/components/ui/button'

interface ToolbarProps {
  running: boolean
  onAutoLayout: () => void
  onRun: () => void
  onExport: () => void
}

export function Toolbar({ running, onAutoLayout, onRun, onExport }: ToolbarProps) {
  const { zoom } = useViewport()

  return (
    <div className="absolute top-4 left-1/2 z-10 flex -translate-x-1/2 items-center gap-1.5 rounded-lg border border-zinc-800 bg-zinc-900/90 px-2 py-1.5 backdrop-blur">
      <div className="mr-2 flex items-center gap-2 pl-1">
        <span className="h-4 w-4 rounded border border-emerald-400/50 bg-emerald-500/20" aria-hidden="true" />
        <span className="text-sm font-semibold tracking-tight text-zinc-100">OpenNodeShift</span>
        <span className="rounded border border-zinc-800 px-1.5 py-0.5 font-mono text-[10px] text-zinc-500">
          STUDIO
        </span>
      </div>

      <Button size="sm" onClick={onAutoLayout} disabled={running} title="Auto layout with ELK">
        <LayoutGrid size={14} strokeWidth={1.5} />
        Auto layout
      </Button>

      <Button size="sm" variant="primary" onClick={onRun} disabled={running} title="Run workflow">
        <Play size={14} strokeWidth={1.5} />
        {running ? 'Running...' : 'Run workflow'}
      </Button>

      <Button size="sm" onClick={onExport} title="Export graph as JSON">
        <Download size={14} strokeWidth={1.5} />
        Export JSON
      </Button>

      <div className="ml-1 border-l border-zinc-800 pl-2 font-mono text-[11px] tabular-nums text-zinc-500">
        <NumberFlow value={Math.round(zoom * 100)} />
        <span>%</span>
      </div>
    </div>
  )
}
