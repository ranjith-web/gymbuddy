import { useQuery } from '@tanstack/react-query'

type Health = { status: string; exercises: number; disclaimer: string }

async function fetchHealth(): Promise<Health> {
  const res = await fetch('/api/health')
  if (!res.ok) throw new Error(`API returned ${res.status}`)
  return res.json()
}

// Day 1 placeholder: proves the React app can reach FastAPI.
// Onboarding, month view and day view replace this on Days 4-5.
export default function App() {
  const health = useQuery({ queryKey: ['health'], queryFn: fetchHealth })

  return (
    <main className="mx-auto flex max-w-2xl flex-col gap-6 px-4 py-12">
      <h1 className="text-3xl font-semibold">GymBuddy</h1>
      {health.isPending && <p>Connecting to the API…</p>}
      {health.isError && (
        <p className="text-red-700">
          Can't reach the API. Start it with <code>uv run uvicorn app.main:app --reload</code> in backend/.
        </p>
      )}
      {health.data && (
        <p>
          API is up. <strong>{health.data.exercises}</strong> exercises loaded.
        </p>
      )}
      <p className="text-sm text-gray-500">{health.data?.disclaimer}</p>
    </main>
  )
}
