export type Option = { value: string; label: string }

export type ProfileOptions = {
  goals: (Option & { note: string })[]
  experience: string[]
  sex: string[]
  joints: Option[]
  equipment_groups: { name: string; items: Option[] }[]
  measurements: Option[]
}

export type Measurement = {
  weight_kg: number
  body_fat_pct?: number | null
  [circumference: string]: number | null | undefined
}

export type ProfileInput = {
  nickname: string
  age: number
  sex: string | null
  height_cm: number
  goal: string
  experience: string
  days_per_week: number
  session_minutes: number
  calorie_target: number | null
  restrictions: string[]
  equipment: string[] | null
  measurement: Measurement
}

export type Profile = Omit<ProfileInput, 'measurement'> & {
  id: number
  created_at: string
  latest_measurement: (Measurement & { id: number; taken_on: string }) | null
}

export type PlanExercise = {
  position: number
  block: string
  slot: string
  exercise_id: string
  name: string
  equipment: string[]
  cues: string[]
  sets: number
  reps: string | null
  hold: string | null
  rest_sec: string
  technique: string | null
  reason: string
}

export type PlanWorkout = {
  id: number
  day_number: number
  week: number
  scheduled_on: string
  template_key: string
  name: string
  completed_at: string | null
  exercises: PlanExercise[]
}

export type Plan = {
  id: number
  user_id: number
  month_index: number
  start_date: string
  summary: string
  week_focus: string[]
  notes: { kind: string; message: string }[]
  absences: { date: string; reason: string | null }[]
  workouts: PlanWorkout[]
}

export type Health = { status: string; exercises: number; disclaimer: string }

export class ApiError extends Error {
  status: number
  fieldErrors: Record<string, string>

  constructor(message: string, status: number, fieldErrors: Record<string, string> = {}) {
    super(message)
    this.status = status
    this.fieldErrors = fieldErrors
  }
}

type ValidationDetail = { loc: (string | number)[]; msg: string }

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...init?.headers },
  })
  if (res.ok) return res.json()

  const body = await res.json().catch(() => null)
  // FastAPI 422s list each bad field; key them by path without the leading "body".
  if (res.status === 422 && Array.isArray(body?.detail)) {
    const fieldErrors: Record<string, string> = {}
    for (const d of body.detail as ValidationDetail[]) {
      fieldErrors[d.loc.slice(1).join('.')] = d.msg.replace(/^Value error, /, '')
    }
    throw new ApiError('Some fields need fixing.', 422, fieldErrors)
  }
  const message = typeof body?.detail === 'string' ? body.detail : `API returned ${res.status}`
  throw new ApiError(message, res.status)
}

export const api = {
  health: () => request<Health>('/api/health'),
  profileOptions: () => request<ProfileOptions>('/api/profile/options'),
  getProfile: (id: number) => request<Profile>(`/api/profile/${id}`),
  createProfile: (input: ProfileInput) =>
    request<Profile>('/api/profile', { method: 'POST', body: JSON.stringify(input) }),
  latestPlan: (userId: number) => request<Plan | null>(`/api/plans/latest?user_id=${userId}`),
  createPlan: (userId: number) =>
    request<Plan>('/api/plans', { method: 'POST', body: JSON.stringify({ user_id: userId }) }),
  addAbsence: (planId: number, date: string, reason: string | null) =>
    request<Plan>(`/api/plans/${planId}/absences`, { method: 'POST', body: JSON.stringify({ date, reason }) }),
  removeAbsence: (planId: number, date: string) =>
    request<Plan>(`/api/plans/${planId}/absences/${date}`, { method: 'DELETE' }),
}

// No accounts in the MVP: the browser remembers which profile it created.
const USER_KEY = 'gymbuddy.userId'
export const storedUserId = {
  get: (): number | null => {
    const v = Number(localStorage.getItem(USER_KEY))
    return Number.isInteger(v) && v > 0 ? v : null
  },
  set: (id: number) => localStorage.setItem(USER_KEY, String(id)),
  clear: () => localStorage.removeItem(USER_KEY),
}
