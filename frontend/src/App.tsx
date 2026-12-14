import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api, ApiError, storedUserId } from './api'
import PlanSection from './PlanView'
import ProfileForm from './ProfileForm'
import ProfileSummary from './ProfileSummary'

export default function App() {
  const health = useQuery({ queryKey: ['health'], queryFn: api.health })
  const [userId, setUserId] = useState(storedUserId.get)
  const queryClient = useQueryClient()

  const profile = useQuery({
    queryKey: ['profile', userId],
    queryFn: () => api.getProfile(userId!),
    enabled: userId !== null,
    retry: (n, err) => !(err instanceof ApiError && err.status === 404) && n < 2,
  })

  // A stored id whose profile is gone (e.g. the DB was reset): fall back to onboarding.
  const missing = profile.error instanceof ApiError && profile.error.status === 404

  function reset() {
    storedUserId.clear()
    setUserId(null)
  }

  let body
  if (health.isError) {
    body = (
      <p className="text-red-700">
        Can't reach the API. Start it with <code>uv run uvicorn app.main:app --reload</code> in backend/.
      </p>
    )
  } else if (userId === null || missing) {
    body = (
      <ProfileForm
        onCreated={(p) => {
          queryClient.setQueryData(['profile', p.id], p)
          storedUserId.set(p.id)
          setUserId(p.id)
        }}
      />
    )
  } else if (profile.data) {
    body = (
      <>
        <ProfileSummary profile={profile.data} onReset={reset} />
        <PlanSection userId={profile.data.id} />
      </>
    )
  } else if (profile.isError) {
    body = <p className="text-red-700">Couldn't load your profile: {profile.error.message}</p>
  } else {
    body = <p>Loading…</p>
  }

  return (
    <main className="mx-auto flex max-w-3xl flex-col gap-8 px-4 py-12">
      <h1 className="text-3xl font-semibold">GymBuddy</h1>
      {body}
      <p className="text-sm text-gray-500">{health.data?.disclaimer}</p>
    </main>
  )
}
