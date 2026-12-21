import { Bot, Send } from 'lucide-react'
import { useState } from 'react'
import { api } from '../api/client'
import type { Plan } from '../api/types'

const PRESETS = ['Where is the risk in this plan?', 'Summarise the plan for the transport manager', 'Why is C07 where it is?']

interface Msg { role: 'user' | 'bot'; text: string; engine?: string }

export function Assistant({ plan }: { plan: Plan }) {
  const [q, setQ] = useState('')
  const [msgs, setMsgs] = useState<Msg[]>([])
  const [busy, setBusy] = useState(false)

  async function ask(question: string) {
    if (!question.trim()) return
    setMsgs((m) => [...m, { role: 'user', text: question }])
    setQ('')
    setBusy(true)
    try {
      const r = await api.ask(question, plan.plan_id)
      setMsgs((m) => [...m, { role: 'bot', text: r.answer, engine: r.engine }])
    } catch (e) {
      setMsgs((m) => [...m, { role: 'bot', text: `Could not answer: ${(e as Error).message}` }])
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="card p-4" data-testid="assistant">
      <div className="flex items-center gap-2 mb-2">
        <Bot size={18} className="text-brand" />
        <h2 className="font-semibold text-base">Planner's assistant</h2>
        <span className="text-[11px] text-ink-soft ml-auto">Reads this plan only · cannot change it</span>
      </div>
      <div className="space-y-2 max-h-72 overflow-auto text-sm" aria-live="polite">
        {msgs.length === 0 && <p className="text-xs text-ink-soft">Ask about a tank ID, a tanker or the risk in the plan. Answers come from Claude when available and from a rules-based summary otherwise.</p>}
        {msgs.map((m, i) => (
          <div key={i} className={m.role === 'user' ? 'text-right' : ''}>
            <div className={`inline-block rounded-lg px-3 py-2 whitespace-pre-wrap text-left ${m.role === 'user' ? 'bg-brand text-white' : 'bg-frost'}`}>{m.text}</div>
            {m.engine && <div className="text-[10px] text-ink-soft mt-0.5">{m.engine === 'claude' ? 'Claude' : 'offline summary'}</div>}
          </div>
        ))}
        {busy && <div className="text-xs text-ink-soft">Thinking…</div>}
      </div>
      <div className="flex flex-wrap gap-1.5 mt-2">
        {PRESETS.map((p) => (
          <button key={p} className="chip bg-frost text-ink hover:bg-brand-soft" onClick={() => ask(p)} disabled={busy}>{p}</button>
        ))}
      </div>
      <form className="flex gap-2 mt-2" onSubmit={(e) => { e.preventDefault(); ask(q) }}>
        <input aria-label="Ask the assistant" value={q} onChange={(e) => setQ(e.target.value)} placeholder="e.g. Why is C12 not in the plan?" className="flex-1 rounded-lg border border-line px-3 py-2 text-sm" />
        <button className="btn-primary" disabled={busy || q.trim().length < 2} aria-label="Send"><Send size={15} /></button>
      </form>
    </div>
  )
}
