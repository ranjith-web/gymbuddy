# GymBuddy — RAG-Based Personal Trainer

## Project Overview

**GymBuddy** is an open-source, RAG-based personal trainer web application. It creates a personalized workout plan based primarily on the user’s fitness goal, daily calorie target, body measurements, experience level, workout frequency, and available time.

Gym equipment is **not the main starting point**. The system first understands the user’s goal and current condition, then creates a monthly workout plan. If the user says during a workout, “Today the hack squat machine is not available,” GymBuddy acts like a personal trainer and immediately suggests an alternative exercise for that specific movement.

The application should not simply list random exercises. It should explain why an exercise was selected, how it supports the user’s goal, and what the user should do next.

## Core Idea

GymBuddy works like a simple personal trainer:

```text
1. Understand the user’s goal
2. Understand current body measurements and daily calorie target
3. Create a one-month workout plan
4. Guide the user day by day
5. Handle real-world problems during a workout
6. Suggest alternatives when a machine is unavailable
7. Reassess progress after one month
8. Generate the next month’s plan
```

## Primary Personalization Inputs

The system should give highest priority to the following inputs:

| Input | Why It Matters |
|---|---|
| Fitness goal | Determines whether the plan focuses on fat loss, muscle gain, strength, endurance, or abdominal development |
| Daily calorie target | Helps align training and recovery with the user’s goal |
| Current weight | Provides a baseline for progress tracking |
| Body measurements | Helps track changes in waist, chest, hips, arms, legs, and other areas |
| Experience level | Prevents beginners from receiving overly complex plans |
| Workout frequency | Determines how workouts are distributed across the week |
| Available workout time | Helps create realistic daily sessions |
| Injuries or restrictions | Helps avoid unsuitable exercises |
| User feedback | Helps adjust future workouts |

## Secondary Input: Gym Equipment

Equipment is important, but it should not control the entire plan from the beginning.

The user may select a gym and available equipment, but the main plan should first be designed around:

- Goal
- Daily calories
- Measurements
- Training experience
- Time availability
- Recovery capacity

If a machine is unavailable during a workout, the system should provide a replacement for that exercise. This makes the application practical in real gym situations.

## User Profile

The user creates a profile with:

- Name or nickname
- Age
- Sex, optional
- Height
- Current weight
- Fitness goal
- Experience level
- Workout days per week
- Session duration
- Daily calorie target
- Injuries, pain, or restrictions
- Preferred workout time
- Gym name, optional
- Available equipment, optional

### Body Measurements

Users can enter optional measurements:

- Weight
- Chest
- Waist
- Hip
- Neck
- Shoulders
- Biceps
- Forearms
- Thighs
- Calves
- Body-fat percentage, optional
- Progress photos, optional and private

Measurements should be used to track progress and adjust the next month’s plan. They should not be used to diagnose medical conditions.

## Fitness Goals

The application can support goals such as:

| Goal | Training Focus |
|---|---|
| Build six-pack abs | Core strength, full-body training, calorie awareness, sustainable activity |
| Lose fat | Strength training, calorie awareness, cardio or daily activity |
| Gain muscle | Progressive overload, compound movements, adequate recovery |
| Improve strength | Compound lifts and gradual progression |
| Improve endurance | Cardio, circuits, and higher-rep training |
| General fitness | Balanced strength, mobility, and cardiovascular activity |

For a “six-pack” goal, the system should create a balanced plan with core exercises, strength training, and calorie/activity guidance. It should clearly explain that visible abdominal muscles depend on both abdominal development and overall body-fat level. It must not promise spot reduction.

## Daily Calorie Target

The user can enter a daily calorie target themselves or receive general educational guidance based on publicly accepted principles.

The application should not prescribe a dangerous calorie deficit or promise rapid weight loss. It should encourage:

- Adequate protein intake
- Whole foods and fiber
- Hydration
- Sleep and recovery
- Sustainable calorie targets
- Professional guidance for medical conditions or eating disorders

Example:

> “Your selected goal is fat loss. Your daily calorie target is 2,000 calories. This workout plan supports muscle retention and calorie expenditure, but nutrition consistency is also important.”

## Monthly Workout Plan

After onboarding, the system creates a one-month plan.

### Plan Structure

A typical plan may include:

- 3 to 5 workout days per week
- 30 to 60 minutes per session
- Strength training
- Core training, if relevant to the goal
- Cardio or daily activity guidance
- Rest days
- Progression from Week 1 to Week 4
- A monthly reassessment at the end

### Example: Six-Pack Goal

| Week | Focus |
|---|---|
| Week 1 | Learn movements, build routine, moderate volume |
| Week 2 | Increase reps, time, or resistance slightly |
| Week 3 | Add exercise variety and increase challenge |
| Week 4 | Consolidate progress and prepare for reassessment |

The plan should include exercises such as:

- Squat or leg press
- Hinge movement such as Romanian deadlift
- Push movement such as bench press or push-up
- Pull movement such as row or lat pulldown
- Core exercises such as plank, dead bug, hanging knee raise, or cable crunch
- Walking, cycling, or other cardio activity

The exact exercises depend on the user’s goal, experience, restrictions, and available equipment.

## Daily Workout Experience

The user opens the app on a workout day and sees:

- Today’s workout
- Exercises in order
- Sets, reps, and rest time
- Short form cues
- Estimated duration
- A button to mark the workout complete
- An option to report an unavailable machine
- An option to report pain or difficulty

Example:

> **Today: Lower Body + Core**  
> 1. Hack Squat — 3 x 10  
> 2. Romanian Deadlift — 3 x 8–10  
> 3. Walking Lunge — 3 x 10 per leg  
> 4. Cable Crunch — 3 x 12–15  
> 5. Plank — 3 x 30–45 seconds

## Machine-Unavailable Substitution

This is a key feature. The user may ask during the workout:

> “Today the hack squat machine is not available. Give me an alternative workout.”

The system should respond like a personal trainer:

> “No problem. Since the hack squat machine is unavailable, use the **leg press** for 3 sets of 10–12 reps. It trains your quadriceps and glutes with a similar lower-body focus. If the leg press is also busy, use **goblet squats** with dumbbells for 3 sets of 10–12 reps.”

### Hack Squat Replacement Logic

A hack squat mainly trains:

- Quadriceps
- Glutes
- Adductors
- Core stability

Possible alternatives include:

| Alternative | Equipment Needed | Why It Is Suitable |
|---|---|---|
| Leg press | Leg press machine | Similar quadriceps and glute focus |
| Barbell back squat | Barbell and squat rack | Similar squat movement pattern |
| Goblet squat | Dumbbell | Beginner-friendly squat alternative |
| Bulgarian split squat | Dumbbells and bench | Unilateral leg strength and balance |
| Walking lunge | Dumbbells or bodyweight | Quadriceps, glutes, balance |
| Step-up | Bench, box, or dumbbells | Low-impact unilateral leg exercise |
| Smith-machine squat | Smith machine | Guided squat variation |

The system should select the best alternative using:

- Same movement pattern
- Similar primary muscles
- User goal
- Experience level
- Available equipment
- Pain or movement restrictions
- Remaining workout time
- Whether the replacement fits the current workout

## Substitution Data Model

Each exercise should have structured metadata.

```json
{
  "id": "hack_squat",
  "name": "Hack Squat",
  "movement_pattern": "squat",
  "primary_muscles": ["quadriceps", "glutes"],
  "secondary_muscles": ["adductors", "core"],
  "equipment": ["hack_squat_machine"],
  "difficulty": "intermediate",
  "impact": "low",
  "joint_stress": {
    "knee": "moderate",
    "lower_back": "low"
  },
  "alternatives": [
    "leg_press",
    "barbell_back_squat",
    "goblet_squat",
    "bulgarian_split_squat",
    "walking_lunge",
    "step_up"
  ],
  "substitution_reasons": {
    "leg_press": "Similar quadriceps and glute focus with machine support",
    "barbell_back_squat": "Similar squat pattern and strong lower-body stimulus",
    "goblet_squat": "Beginner-friendly dumbbell-based squat alternative",
    "bulgarian_split_squat": "Unilateral leg development and balance",
    "walking_lunge": "Uses similar muscles with more balance demand",
    "step_up": "Low-impact unilateral alternative"
  }
}
```

## RAG Pipeline

### High-Level Architecture

```text
User profile, goal, calories, measurements
                  |
                  v
Monthly plan generation
                  |
                  v
Daily workout display
                  |
                  v
User reports unavailable machine
                  |
                  v
Identify exercise and training purpose
                  |
                  v
Hard filtering
                  |
                  v
Vector retrieval
                  |
                  v
Reranking
                  |
                  v
LLM explanation and replacement
                  |
                  v
Validated alternative workout
```

### Filtering Before RAG

The system should apply hard rules before semantic search:

```text
movement_pattern IN ["squat", "lunge", "step_up"]
AND equipment ⊆ available_equipment
AND difficulty <= user_experience_level
AND NOT overlapping(contraindications, user_restrictions)
```

Then RAG ranks the remaining exercises based on similarity to the original exercise, user goal, muscles trained, and user context.

This prevents the model from recommending an exercise that is similar in text but unsafe or impossible with the available equipment.

## LLM Prompt Template

```text
You are a personal trainer assistant. Create or modify a workout plan
using ONLY the provided candidate exercise IDs.

User profile:
- Goal: build visible abdominal muscles
- Experience: beginner
- Daily calorie target: 2,000 calories
- Current weight: 78 kg
- Waist: 92 cm
- Chest: 102 cm
- Biceps: 33 cm
- Thigh: 58 cm
- Workout days per week: 4
- Session duration: 45 minutes
- Restrictions: knee discomfort during deep squats

Today’s planned exercise:
- Hack squat, 3 x 10

User request:
“The hack squat machine is not available today. Give me an alternative.”

Candidate exercises:
[ID, name, movement_pattern, muscles, equipment, difficulty,
joint_stress, contraindications, instructions, source_url]

Rules:
1. Preserve the main training purpose of the original exercise.
2. Use only exercises from the candidate list.
3. Respect available equipment and user restrictions.
4. Do not invent exercises or use IDs outside the candidate list.
5. Explain why the alternative is suitable.
6. If no safe alternative is available, clearly say so.
7. Return JSON with:
   - replacement_exercise_id
   - name
   - sets
   - reps
   - rest
   - reason
   - form_cues
   - backup_alternative
   - source_ids
```

## Monthly Reassessment

At the end of each month, the user enters updated measurements.

### Example Progress Review

| Measurement | Month 1 | Month 2 | Change |
|---|---:|---:|---:|
| Weight | 78 kg | 76.5 kg | -1.5 kg |
| Waist | 92 cm | 89 cm | -3 cm |
| Chest | 102 cm | 103 cm | +1 cm |
| Biceps | 33 cm | 34 cm | +1 cm |
| Thigh | 58 cm | 59 cm | +1 cm |

Based on the changes, the system can:

- Continue the current approach if progress is positive.
- Increase difficulty gradually if the user is adapting well.
- Reduce volume if the user reports fatigue or poor recovery.
- Replace exercises that cause discomfort.
- Adjust cardio or daily activity guidance.
- Suggest reviewing nutrition and recovery with a qualified professional if needed.

The system should not make medical conclusions from measurements alone.

## Safety and Limitations

GymBuddy provides general fitness education, not medical advice.

The application must:

- Include a visible disclaimer.
- Avoid diagnosing injuries or medical conditions.
- Avoid promising guaranteed fat loss, muscle gain, or visible abs.
- Avoid extreme calorie restriction or unsafe training advice.
- Direct users with chest pain, dizziness, recent surgery, pregnancy complications, or persistent pain to a qualified professional.
- Allow users to report pain and remove or replace exercises.
- Keep personal measurements private and secure.

Example disclaimer:

> GymBuddy provides general fitness information for educational purposes. It does not provide medical advice or diagnose health conditions. Consult a qualified healthcare or fitness professional before beginning a new exercise program, especially if you have pain, an injury, or a medical condition.

## Tech Stack Suggestion

| Layer | Recommended Option |
|---|---|
| Frontend | React or Next.js |
| Backend | FastAPI or Node.js |
| Database | PostgreSQL or SQLite |
| Exercise data | JSON, CSV, or PostgreSQL |
| Embeddings | Open-source embedding model or hosted embedding API |
| Vector store | Chroma, Qdrant, pgvector, or FAISS |
| LLM | OpenAI, Anthropic, Gemini, or a local open-source model |
| Authentication | Required when storing personal measurements and calorie data |

## Minimum Viable Product

The first version should include:

1. User onboarding with goal, experience, calorie target, and measurements.
2. One-month workout plan generation.
3. Daily workout view.
4. Workout completion tracking.
5. “Machine unavailable” substitution feature.
6. RAG-based exercise retrieval.
7. Source citations.
8. Monthly measurement update.
9. Next-month plan generation.
10. Safety disclaimer and feedback option.

## Future Enhancements

- Tamil and English language support.
- Exercise video demonstrations.
- Nutrition meal suggestions based on general principles.
- Wearable-device integration.
- Gym-specific equipment mapping.
- Trainer review mode.
- Community-contributed exercise datasets.
- Advanced body-composition tracking.

## Open-Source Project Structure

```text
gymbuddy/
├── README.md
├── LICENSE
├── docs/
│   ├── architecture.md
│   ├── data-schema.md
│   ├── substitution-rules.md
│   └── safety-guidelines.md
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── rag/
│   │   ├── filters/
│   │   ├── planning/
│   │   ├── measurements/
│   │   ├── models/
│   │   └── api/
│   └── tests/
├── frontend/
│   ├── src/
│   └── public/
├── data/
│   ├── exercises.json
│   ├── substitutions.json
│   └── sources.json
├── scripts/
│   ├── ingest_data.py
│   ├── create_embeddings.py
│   └── evaluate_rag.py
└── .env.example
```

## Evaluation Plan

| Test Case | Expected Behavior |
|---|---|
| “I want six-pack abs” | Creates a balanced monthly plan with core work and realistic expectations |
| “My daily calorie target is 2,000” | Aligns workout guidance with the user’s goal without giving unsafe diet advice |
| “Hack squat machine is unavailable today” | Suggests an alternative with similar training purpose |
| “Leg press is also unavailable” | Suggests another valid alternative based on equipment and restrictions |
| “I have knee pain during squats” | Avoids unsuitable exercises and suggests lower-stress options |
| “No equipment at home” | Creates a bodyweight-only plan |
| “My waist decreased after one month” | Updates the next month’s plan based on progress |
| “I have a heart condition” | Does not prescribe; directs user to medical clearance |

## Why This Project Is Useful

GymBuddy solves a real problem: people want a personalized workout plan based on their goal, body measurements, and daily calorie target, but they also need practical help when gym equipment is unavailable. By acting like a personal trainer, the app can guide users through their monthly plan and instantly adjust today’s workout when needed.

This project also provides strong hands-on experience with RAG, embeddings, vector search, structured filtering, exercise substitution, prompt engineering, citations, personalization, and evaluation.
