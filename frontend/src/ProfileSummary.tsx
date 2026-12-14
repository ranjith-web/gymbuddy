import type { Profile } from './api'

const pretty = (s: string) => s.replace(/_/g, ' ')

export default function ProfileSummary({ profile, onReset }: { profile: Profile; onReset: () => void }) {
  const m = profile.latest_measurement
  const rows: [string, string][] = [
    ['Goal', pretty(profile.goal)],
    ['Experience', profile.experience],
    ['Schedule', `${profile.days_per_week} days a week, ${profile.session_minutes} min`],
    ['Height', `${profile.height_cm} cm`],
    ['Weight', m ? `${m.weight_kg} kg (${m.taken_on})` : '—'],
    ['Calories', profile.calorie_target ? `${profile.calorie_target} kcal/day` : 'Not tracked'],
    ['Joints to protect', profile.restrictions.length ? profile.restrictions.map(pretty).join(', ') : 'None'],
    ['Equipment', profile.equipment ? profile.equipment.map(pretty).join(', ') : 'Full gym'],
  ]

  return (
    <section className="flex flex-col gap-3">
      <h2 className="text-2xl font-semibold">Hi, {profile.nickname}</h2>
      <details className="rounded-lg border border-gray-200 p-4 text-sm">
        <summary className="cursor-pointer font-medium text-gray-800">Your profile</summary>
        <dl className="mt-3 grid grid-cols-[max-content_1fr] gap-x-6 gap-y-2">
          {rows.map(([k, v]) => (
            <div key={k} className="contents">
              <dt className="text-gray-500">{k}</dt>
              <dd>{v}</dd>
            </div>
          ))}
        </dl>
        <button type="button" onClick={onReset} className="mt-3 text-gray-500 underline hover:text-gray-800">
          Start over with a new profile
        </button>
      </details>
    </section>
  )
}
