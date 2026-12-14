import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api, type Plan, type PlanExercise, type PlanWorkout } from './api'

const TECHNIQUES: Record<string, { label: string; tip: string }> = {
  eccentric_3s: { label: '3s lowering', tip: 'Take 3 seconds to lower the weight on every rep.' },
  drop_set: { label: 'Drop set', tip: 'On the last set, go to failure, drop the weight by about 25% and keep going.' },
  superset: { label: 'Superset', tip: 'Do this back to back with the other superset exercise, then rest.' },
}

const DAY_COLORS: Record<string, string> = {
  A: 'bg-sky-100 text-sky-900 border-sky-200',
  B: 'bg-amber-100 text-amber-900 border-amber-200',
  C: 'bg-rose-100 text-rose-900 border-rose-200',
  D: 'bg-emerald-100 text-emerald-900 border-emerald-200',
}

// Dates from the API are plain YYYY-MM-DD; parse as local dates, not UTC.
const parse = (iso: string) => {
  const [y, m, d] = iso.split('-').map(Number)
  return new Date(y, m - 1, d)
}
const isoOf = (d: Date) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
const fmt = (iso: string, opts: Intl.DateTimeFormatOptions) => parse(iso).toLocaleDateString(undefined, opts)

export default function PlanSection({ userId }: { userId: number }) {
  const queryClient = useQueryClient()
  const plan = useQuery({
    queryKey: ['plan', userId],
    queryFn: () => api.latestPlan(userId),
  })
  const generate = useMutation({
    mutationFn: () => api.createPlan(userId),
    onSuccess: (p) => queryClient.setQueryData(['plan', userId], p),
  })

  if (plan.isPending) return <p>Loading your plan…</p>
  if (plan.isError) return <p className="text-red-700">Couldn't load your plan: {plan.error.message}</p>

  if (plan.data === null) {
    return (
      <section className="flex flex-col items-start gap-3 rounded-lg border border-dashed border-gray-300 p-6">
        <h2 className="text-xl font-semibold">Your first month</h2>
        <p className="text-gray-600">
          GymBuddy builds four weeks of workouts from your goal, schedule, equipment and the joints you want to protect.
        </p>
        <button
          type="button"
          onClick={() => generate.mutate()}
          disabled={generate.isPending}
          className="rounded-md bg-gray-900 px-5 py-2.5 font-medium text-white hover:bg-gray-700 disabled:opacity-50"
        >
          {generate.isPending ? 'Building your month…' : 'Generate my plan'}
        </button>
        {generate.isError && <p className="text-red-700">{generate.error.message}</p>}
      </section>
    )
  }

  return <PlanCalendar plan={plan.data} userId={userId} />
}

const DAY_MS = 24 * 60 * 60 * 1000

function PlanCalendar({ plan, userId }: { plan: Plan; userId: number }) {
  const queryClient = useQueryClient()
  const byDate = new Map(plan.workouts.map((w) => [w.scheduled_on, w]))
  const absences = new Map(plan.absences.map((a) => [a.date, a]))
  const [today] = useState(() => isoOf(new Date()))
  const [selectedId, setSelectedId] = useState<number | undefined>(
    () => (plan.workouts.find((w) => w.scheduled_on >= today) ?? plan.workouts[0])?.id,
  )
  const [selectedAbsence, setSelectedAbsence] = useState<string | null>(null)
  const selected = plan.workouts.find((w) => w.id === selectedId)

  const save = (p: Plan) => queryClient.setQueryData(['plan', userId], p)
  const undo = useMutation({
    mutationFn: (date: string) => api.removeAbsence(plan.id, date),
    onSuccess: (p) => {
      save(p)
      setSelectedAbsence(null)
    },
  })

  // Leave days can push workouts past four weeks, so the grid grows to fit.
  const start = parse(plan.start_date)
  const lastDate = plan.workouts.reduce((m, w) => (w.scheduled_on > m ? w.scheduled_on : m), plan.start_date)
  const rows = Math.max(4, Math.floor((parse(lastDate).getTime() - start.getTime()) / DAY_MS / 7) + 1)
  const weeks = Array.from({ length: rows }, (_, wi) => {
    const days = Array.from({ length: 7 }, (_, di) => {
      const d = new Date(start)
      d.setDate(start.getDate() + wi * 7 + di)
      return isoOf(d)
    })
    const programWeeks = [...new Set(days.map((d) => byDate.get(d)?.week).filter((w): w is number => !!w))]
    let label = ''
    if (programWeeks.length === 1) label = `Week ${programWeeks[0]}. ${plan.week_focus[programWeeks[0] - 1] ?? ''}`
    else if (programWeeks.length > 1) label = `Weeks ${Math.min(...programWeeks)}–${Math.max(...programWeeks)}.`
    return { days, label }
  })

  return (
    <section className="flex flex-col gap-6">
      <div className="flex flex-col gap-2">
        <h2 className="text-xl font-semibold">
          Month {plan.month_index}{' '}
          <span className="font-normal text-gray-500">
            from {fmt(plan.start_date, { weekday: 'short', day: 'numeric', month: 'short' })}
          </span>
        </h2>
        <p className="whitespace-pre-line text-sm text-gray-600">{plan.summary}</p>
      </div>

      {plan.notes.length > 0 && (
        <details className="rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
          <summary className="cursor-pointer font-medium">
            {plan.notes.length} adjustment{plan.notes.length > 1 ? 's' : ''} made for you
          </summary>
          <ul className="mt-2 list-disc pl-5">
            {plan.notes.map((n) => (
              <li key={n.message}>{n.message}</li>
            ))}
          </ul>
        </details>
      )}

      {plan.absences.length > 0 && (
        <p className="text-sm text-gray-600">
          {plan.absences.length} leave day{plan.absences.length > 1 ? 's' : ''} taken. Your workouts moved forward, so this
          month now ends {fmt(lastDate, { weekday: 'short', day: 'numeric', month: 'short' })}.
        </p>
      )}

      <div className="flex flex-col gap-3">
        <div className="grid grid-cols-7 gap-1 text-center text-xs text-gray-500">
          {weeks[0].days.map((d) => (
            <div key={d}>{fmt(d, { weekday: 'short' })}</div>
          ))}
        </div>
        {weeks.map((week, wi) => (
          <div key={wi} className="flex flex-col gap-1">
            {week.label && <p className="text-xs text-gray-500">{week.label}</p>}
            <div className="grid grid-cols-7 gap-1">
              {week.days.map((d) => {
                const w = byDate.get(d)
                if (absences.has(d)) {
                  const on = selectedAbsence === d
                  return (
                    <button
                      key={d}
                      type="button"
                      onClick={() => {
                        setSelectedAbsence(d)
                        setSelectedId(undefined)
                      }}
                      className={`flex h-16 flex-col rounded-md border border-dashed border-gray-400 bg-[repeating-linear-gradient(135deg,transparent,transparent_6px,rgba(0,0,0,0.05)_6px,rgba(0,0,0,0.05)_12px)] p-1.5 text-left text-xs text-gray-600 ${
                        on ? 'ring-2 ring-gray-900' : ''
                      }`}
                    >
                      <span>{parse(d).getDate()}</span>
                      <span className="mt-auto text-sm font-semibold">Absent</span>
                    </button>
                  )
                }
                if (!w) {
                  return (
                    <div key={d} className="flex h-16 flex-col rounded-md bg-gray-50 p-1.5 text-xs text-gray-400">
                      <span>{parse(d).getDate()}</span>
                      <span className="mt-auto">Rest</span>
                    </div>
                  )
                }
                const on = w.id === selectedId
                return (
                  <button
                    key={d}
                    type="button"
                    onClick={() => {
                      setSelectedId(w.id)
                      setSelectedAbsence(null)
                    }}
                    className={`flex h-16 flex-col rounded-md border p-1.5 text-left text-xs ${DAY_COLORS[w.template_key] ?? ''} ${
                      on ? 'ring-2 ring-gray-900' : ''
                    } ${d === today ? 'font-semibold' : ''}`}
                  >
                    <span>{parse(d).getDate()}</span>
                    <span className="mt-auto text-sm font-semibold">Day {w.template_key}</span>
                  </button>
                )
              })}
            </div>
          </div>
        ))}
      </div>

      {selectedAbsence && (
        <article className="flex flex-col items-start gap-3 rounded-lg border border-gray-200 p-5">
          <h3 className="text-lg font-semibold">
            Leave on {fmt(selectedAbsence, { weekday: 'long', day: 'numeric', month: 'long' })}
          </h3>
          {absences.get(selectedAbsence)?.reason && (
            <p className="text-sm text-gray-600">Reason: {absences.get(selectedAbsence)?.reason}</p>
          )}
          <p className="text-sm text-gray-600">Undoing it moves your workouts back one training day.</p>
          <button
            type="button"
            onClick={() => undo.mutate(selectedAbsence)}
            disabled={undo.isPending}
            className="rounded-md border border-gray-300 px-4 py-2 text-sm font-medium hover:border-gray-500 disabled:opacity-50"
          >
            {undo.isPending ? 'Undoing…' : 'Undo leave'}
          </button>
          {undo.isError && <p className="text-sm text-red-700">{undo.error.message}</p>}
        </article>
      )}

      {selected && <WorkoutDetail workout={selected} planId={plan.id} onSaved={save} />}
    </section>
  )
}

function LeaveButton({ workout, planId, onSaved }: { workout: PlanWorkout; planId: number; onSaved: (p: Plan) => void }) {
  const [open, setOpen] = useState(false)
  const [reason, setReason] = useState('')
  const [movedTo, setMovedTo] = useState<string | null>(null)
  const date = workout.scheduled_on
  const take = useMutation({
    mutationFn: () => api.addAbsence(planId, date, reason.trim() || null),
    onSuccess: (p) => {
      onSaved(p)
      setOpen(false)
      setReason('')
      setMovedTo(p.workouts.find((w) => w.id === workout.id)?.scheduled_on ?? null)
    },
  })

  if (workout.completed_at) return null
  if (movedTo && movedTo === date) {
    return (
      <p className="text-sm text-gray-600">
        Moved here because of your leave. Later workouts shifted too.
      </p>
    )
  }
  if (!open) {
    return (
      <button
        type="button"
        onClick={() => {
          setOpen(true)
          setMovedTo(null)
        }}
        className="self-start text-sm text-gray-600 underline hover:text-gray-900"
      >
        Can't train this day?
      </button>
    )
  }
  return (
    <div className="flex flex-col gap-2 rounded-md bg-gray-50 p-3 text-sm">
      <p>
        Mark {fmt(date, { weekday: 'long', day: 'numeric', month: 'short' })} as leave. This workout and every one after it
        move to the next training day.
      </p>
      <label className="flex flex-col gap-1">
        <span className="text-gray-600">Reason (optional)</span>
        <input
          id="leave-reason"
          value={reason}
          maxLength={200}
          onChange={(e) => setReason(e.target.value)}
          className="rounded-md border border-gray-300 px-3 py-2 text-base"
          placeholder="Travel, sick, busy…"
        />
      </label>
      <div className="flex gap-2">
        <button
          type="button"
          onClick={() => take.mutate()}
          disabled={take.isPending}
          className="rounded-md bg-gray-900 px-4 py-2 font-medium text-white hover:bg-gray-700 disabled:opacity-50"
        >
          {take.isPending ? 'Saving…' : 'Mark as leave'}
        </button>
        <button type="button" onClick={() => setOpen(false)} className="rounded-md px-4 py-2 text-gray-600 hover:text-gray-900">
          Cancel
        </button>
      </div>
      {take.isError && <p className="text-red-700">{take.error.message}</p>}
    </div>
  )
}

function dose(x: PlanExercise) {
  return `${x.sets} × ${x.reps ?? x.hold}`
}

function WorkoutDetail({ workout, planId, onSaved }: { workout: PlanWorkout; planId: number; onSaved: (p: Plan) => void }) {
  // Group consecutive exercises by block for headings.
  const groups: { block: string; items: PlanExercise[] }[] = []
  for (const x of workout.exercises) {
    const last = groups.at(-1)
    if (last && last.block === x.block) last.items.push(x)
    else groups.push({ block: x.block, items: [x] })
  }

  return (
    <article className="flex flex-col gap-4 rounded-lg border border-gray-200 p-5">
      <header>
        <p className="text-sm text-gray-500">
          Workout {workout.day_number} · Week {workout.week} ·{' '}
          {fmt(workout.scheduled_on, { weekday: 'long', day: 'numeric', month: 'long' })}
        </p>
        <h3 className="text-lg font-semibold">
          Day {workout.template_key}: {workout.name}
        </h3>
      </header>

      <LeaveButton key={workout.id} workout={workout} planId={planId} onSaved={onSaved} />

      {workout.exercises.length === 0 && (
        <p className="text-sm text-gray-600">No exercises fit your equipment for this day. See the adjustments above.</p>
      )}

      {groups.map((g, gi) => (
        <div key={gi} className="flex flex-col gap-2">
          <h4 className="text-xs font-semibold uppercase tracking-wide text-gray-500">{g.block}</h4>
          <ol className="flex flex-col divide-y divide-gray-100">
            {g.items.map((x) => (
              <li key={x.position} className="py-2">
                <details>
                  <summary className="flex cursor-pointer list-none items-baseline gap-3">
                    <span className="flex-1 font-medium">{x.name}</span>
                    {x.technique && (
                      <span
                        title={TECHNIQUES[x.technique]?.tip}
                        className="rounded-full bg-gray-900 px-2 py-0.5 text-xs text-white"
                      >
                        {TECHNIQUES[x.technique]?.label ?? x.technique}
                      </span>
                    )}
                    <span className="tabular-nums text-sm text-gray-700">{dose(x)}</span>
                    <span className="w-24 text-right text-xs text-gray-500">rest {x.rest_sec}s</span>
                  </summary>
                  <div className="mt-2 flex flex-col gap-1 pl-1 text-sm text-gray-600">
                    <p className="italic">{x.reason}</p>
                    {x.technique && TECHNIQUES[x.technique] && <p className="text-gray-800">{TECHNIQUES[x.technique].tip}</p>}
                    <ul className="list-disc pl-5">
                      {x.cues.map((c) => (
                        <li key={c}>{c}</li>
                      ))}
                    </ul>
                    <p className="text-xs text-gray-500">Equipment: {x.equipment.map((e) => e.replace(/_/g, ' ')).join(', ')}</p>
                  </div>
                </details>
              </li>
            ))}
          </ol>
        </div>
      ))}
    </article>
  )
}
