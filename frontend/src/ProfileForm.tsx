import { useMutation, useQuery } from '@tanstack/react-query'
import { useState, type FormEvent, type ReactNode } from 'react'
import { api, ApiError, type Profile, type ProfileInput, type ProfileOptions } from './api'

const input =
  'w-full rounded-md border border-gray-300 px-3 py-2 focus:border-gray-900 focus:outline-none focus:ring-1 focus:ring-gray-900'

function Field({ label, hint, error, children }: { label: string; hint?: string; error?: string; children: ReactNode }) {
  return (
    <label className="flex flex-col gap-1 text-sm">
      <span className="font-medium text-gray-800">{label}</span>
      {children}
      {hint && !error && <span className="text-gray-500">{hint}</span>}
      {error && <span className="text-red-700">{error}</span>}
    </label>
  )
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <fieldset className="flex flex-col gap-4 rounded-lg border border-gray-200 p-5">
      <legend className="px-1 text-base font-semibold">{title}</legend>
      {children}
    </fieldset>
  )
}

function toggle(list: string[], value: string) {
  return list.includes(value) ? list.filter((v) => v !== value) : [...list, value]
}

const num = (s: string) => (s.trim() === '' ? null : Number(s))

export default function ProfileForm({ onCreated }: { onCreated: (p: Profile) => void }) {
  const options = useQuery({ queryKey: ['profile-options'], queryFn: api.profileOptions })

  if (options.isPending) return <p>Loading…</p>
  if (options.isError) return <p className="text-red-700">Couldn't load the form: {options.error.message}</p>
  return <Form options={options.data} onCreated={onCreated} />
}

function Form({ options, onCreated }: { options: ProfileOptions; onCreated: (p: Profile) => void }) {
  // Number fields are kept as strings while typing, then converted on submit.
  const [f, setF] = useState({
    nickname: '',
    age: '',
    sex: '',
    height_cm: '',
    goal: options.goals[0].value,
    experience: 'beginner',
    days_per_week: '6',
    session_minutes: '75',
    calorie_target: '',
    weight_kg: '',
    body_fat_pct: '',
  })
  const [circ, setCirc] = useState<Record<string, string>>({})
  const [restrictions, setRestrictions] = useState<string[]>([])
  const [fullGym, setFullGym] = useState(true)
  const [equipment, setEquipment] = useState<string[]>([])

  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value })

  const create = useMutation({ mutationFn: api.createProfile, onSuccess: onCreated })
  const errors = create.error instanceof ApiError ? create.error.fieldErrors : {}

  function submit(e: FormEvent) {
    e.preventDefault()
    const body: ProfileInput = {
      nickname: f.nickname,
      age: Number(f.age),
      sex: f.sex || null,
      height_cm: Number(f.height_cm),
      goal: f.goal,
      experience: f.experience,
      days_per_week: Number(f.days_per_week),
      session_minutes: Number(f.session_minutes),
      calorie_target: num(f.calorie_target),
      restrictions,
      equipment: fullGym ? null : equipment,
      measurement: {
        weight_kg: Number(f.weight_kg),
        body_fat_pct: num(f.body_fat_pct),
        ...Object.fromEntries(options.measurements.map((m) => [m.value, num(circ[m.value] ?? '')])),
      },
    }
    create.mutate(body)
  }

  const goal = options.goals.find((g) => g.value === f.goal)

  return (
    <form onSubmit={submit} className="flex flex-col gap-6">
      <div>
        <h2 className="text-2xl font-semibold">Create your profile</h2>
        <p className="text-gray-600">GymBuddy uses this to build your first month of workouts.</p>
      </div>

      <Section title="About you">
        <Field label="Nickname" error={errors.nickname}>
          <input className={input} value={f.nickname} onChange={set('nickname')} required maxLength={40} />
        </Field>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <Field label="Age" error={errors.age}>
            <input className={input} type="number" min={13} max={100} value={f.age} onChange={set('age')} required />
          </Field>
          <Field label="Height (cm)" error={errors.height_cm}>
            <input className={input} type="number" min={100} max={250} step="0.1" value={f.height_cm} onChange={set('height_cm')} required />
          </Field>
          <Field label="Sex (optional)" error={errors.sex}>
            <select className={input} value={f.sex} onChange={set('sex')}>
              <option value="">Prefer not to say</option>
              {options.sex.map((s) => (
                <option key={s} value={s}>
                  {s[0].toUpperCase() + s.slice(1)}
                </option>
              ))}
            </select>
          </Field>
        </div>
      </Section>

      <Section title="Goal and training">
        <Field label="Main goal" hint={goal?.note} error={errors.goal}>
          <select className={input} value={f.goal} onChange={set('goal')}>
            {options.goals.map((g) => (
              <option key={g.value} value={g.value}>
                {g.label}
              </option>
            ))}
          </select>
        </Field>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <Field label="Experience" error={errors.experience}>
            <select className={input} value={f.experience} onChange={set('experience')}>
              {options.experience.map((x) => (
                <option key={x} value={x}>
                  {x[0].toUpperCase() + x.slice(1)}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Days per week" error={errors.days_per_week}>
            <select className={input} value={f.days_per_week} onChange={set('days_per_week')}>
              {[3, 4, 5, 6].map((d) => (
                <option key={d}>{d}</option>
              ))}
            </select>
          </Field>
          <Field label="Minutes per session" error={errors.session_minutes}>
            <input className={input} type="number" min={20} max={150} step={5} value={f.session_minutes} onChange={set('session_minutes')} required />
          </Field>
        </div>
        <Field
          label="Daily calorie target (optional)"
          hint="At least 1,200. Leave blank if you don't track calories."
          error={errors.calorie_target}
        >
          <input className={input} type="number" min={1200} max={6000} step={50} value={f.calorie_target} onChange={set('calorie_target')} />
        </Field>
      </Section>

      <Section title="Measurements">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <Field label="Weight (kg)" error={errors['measurement.weight_kg']}>
            <input className={input} type="number" min={25} max={350} step="0.1" value={f.weight_kg} onChange={set('weight_kg')} required />
          </Field>
          <Field label="Body fat % (optional)" error={errors['measurement.body_fat_pct']}>
            <input className={input} type="number" min={2} max={70} step="0.1" value={f.body_fat_pct} onChange={set('body_fat_pct')} />
          </Field>
        </div>
        <details className="text-sm">
          <summary className="cursor-pointer font-medium text-gray-800">
            Body measurements in cm (optional, used to track progress)
          </summary>
          <div className="mt-4 grid grid-cols-2 gap-4 sm:grid-cols-3">
            {options.measurements.map((m) => (
              <Field key={m.value} label={m.label} error={errors[`measurement.${m.value}`]}>
                <input
                  className={input}
                  type="number"
                  min={1}
                  step="0.1"
                  value={circ[m.value] ?? ''}
                  onChange={(e) => setCirc({ ...circ, [m.value]: e.target.value })}
                />
              </Field>
            ))}
          </div>
        </details>
      </Section>

      <Section title="Joints to protect">
        <p className="-mt-2 text-sm text-gray-600">
          Tick any joint that hurts or has an injury. GymBuddy will skip exercises that load it heavily.
        </p>
        <div className="flex flex-wrap gap-2">
          {options.joints.map((j) => (
            <Chip key={j.value} on={restrictions.includes(j.value)} onClick={() => setRestrictions(toggle(restrictions, j.value))}>
              {j.label}
            </Chip>
          ))}
        </div>
      </Section>

      <Section title="Equipment">
        <div className="flex flex-col gap-2 text-sm">
          <label className="flex items-center gap-2">
            <input type="radio" checked={fullGym} onChange={() => setFullGym(true)} />
            I train at a full commercial gym
          </label>
          <label className="flex items-center gap-2">
            <input type="radio" checked={!fullGym} onChange={() => setFullGym(false)} />
            I'll pick what I have (bodyweight is always included)
          </label>
        </div>
        {!fullGym && (
          <div className="flex flex-col gap-4">
            {options.equipment_groups.map((g) => (
              <div key={g.name}>
                <h3 className="mb-2 text-sm font-medium text-gray-800">{g.name}</h3>
                <div className="flex flex-wrap gap-2">
                  {g.items.map((e) => (
                    <Chip key={e.value} on={equipment.includes(e.value)} onClick={() => setEquipment(toggle(equipment, e.value))}>
                      {e.label}
                    </Chip>
                  ))}
                </div>
              </div>
            ))}
          </div>
        )}
      </Section>

      {create.isError && <p className="text-red-700">{create.error.message}</p>}
      <button
        type="submit"
        disabled={create.isPending}
        className="self-start rounded-md bg-gray-900 px-5 py-2.5 font-medium text-white hover:bg-gray-700 disabled:opacity-50"
      >
        {create.isPending ? 'Saving…' : 'Create profile'}
      </button>
    </form>
  )
}

function Chip({ on, onClick, children }: { on: boolean; onClick: () => void; children: ReactNode }) {
  return (
    <button
      type="button"
      aria-pressed={on}
      onClick={onClick}
      className={`rounded-full border px-3 py-1 text-sm ${
        on ? 'border-gray-900 bg-gray-900 text-white' : 'border-gray-300 text-gray-700 hover:border-gray-500'
      }`}
    >
      {children}
    </button>
  )
}
