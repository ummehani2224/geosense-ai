import React, { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Activity,
  AlertCircle,
  BookOpen,
  Calendar,
  CheckCircle2,
  HeartPulse,
  Home,
  Leaf,
  Save,
  Shield,
  Trash2,
} from 'lucide-react';

import { Button, Card, EmptyState, SkeletonBlock, StatusPill } from '@/components/ui/Primitives';
import { ApiError, api } from '@/services/apiClient';
import { useAppStore } from '@/stores/appStore';
import type { UserHealthPreferences } from '@/types/api';

const ACTIVITY_OPTIONS = [
  'Walking',
  'Running',
  'Cycling',
  'Outdoor sports',
  'Commuting',
  'School or college travel',
];

export const PersonalHealthAdvisorPage: React.FC = () => {
  const queryClient = useQueryClient();
  const { selectedCityId, pollutant } = useAppStore();
  const [feedback, setFeedback] = useState<string | null>(null);
  const [formState, setFormState] = useState<Partial<UserHealthPreferences>>({
    age_group: 'adult_18_64',
    preferred_locality: '',
    outdoor_activities: ['Walking', 'Commuting'],
    commute_pattern: 'public_transit',
    exercise_preference: 'morning_moderate',
    typical_outdoor_hours: 2,
    respiratory_sensitivity: false,
    asthma_or_respiratory_condition: false,
    cardiovascular_sensitivity: false,
    pregnancy_disclosed: false,
    llm_personalization_consent: false,
  });

  const { data: prefs } = useQuery({
    queryKey: ['health-preferences'],
    queryFn: api.getHealthPreferences,
  });

  const {
    data: advisory,
    isLoading,
    isError,
    error,
  } = useQuery({
    queryKey: ['health-advisory', selectedCityId, pollutant],
    queryFn: () => api.getHealthAdvisory(selectedCityId, pollutant),
    enabled: Boolean(selectedCityId),
  });

  useEffect(() => {
    if (prefs?.configured) {
      setFormState(prefs);
    }
  }, [prefs]);

  const saveMutation = useMutation({
    mutationFn: () =>
      api.updateHealthPreferences({
        ...formState,
        preferred_city_id: selectedCityId,
      }),
    onSuccess: () => {
      setFeedback('Health preferences saved (sensitive disclosures encrypted at rest).');
      queryClient.invalidateQueries({ queryKey: ['health-preferences'] });
      queryClient.invalidateQueries({ queryKey: ['health-advisory'] });
    },
    onError: (err) => setFeedback(err instanceof ApiError ? err.message : 'Unable to save preferences.'),
  });

  const deleteMutation = useMutation({
    mutationFn: () => api.deleteHealthPreferences(),
    onSuccess: () => {
      setFeedback('All personal health preferences have been permanently deleted.');
      setFormState({
        age_group: '',
        preferred_locality: '',
        outdoor_activities: ['Walking', 'Commuting'],
        commute_pattern: '',
        exercise_preference: '',
        typical_outdoor_hours: 1,
        respiratory_sensitivity: false,
        asthma_or_respiratory_condition: false,
        cardiovascular_sensitivity: false,
        pregnancy_disclosed: false,
        llm_personalization_consent: false,
      });
      queryClient.invalidateQueries({ queryKey: ['health-preferences'] });
      queryClient.invalidateQueries({ queryKey: ['health-advisory'] });
    },
  });

  const toggleActivity = (act: string) => {
    const current = formState.outdoor_activities || [];
    const next = current.includes(act) ? current.filter((a) => a !== act) : [...current, act];
    setFormState({ ...formState, outdoor_activities: next });
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="font-display text-xl sm:text-2xl font-semibold text-ink flex items-center gap-2">
            <HeartPulse className="h-5 w-5 text-accent shrink-0" /> Personal Health Advisor
          </h1>
          <p className="mt-1 text-xs text-muted">
            Evidence-based pollution exposure precautions, 10-day outdoor activity awareness, indoor air guidance, and
            individual emission reduction steps.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {advisory?.data_freshness && (
            <StatusPill status="available" label={`Obs: ${new Date(advisory.data_freshness).toLocaleDateString()}`} />
          )}
          <StatusPill
            status={advisory?.llm_status === 'available' ? 'available' : 'not_configured'}
            label={advisory?.llm_status === 'available' ? 'AI Synthesis Active' : 'Evidence-Based Mode'}
          />
        </div>
      </div>

      {/* Medical Safety & Urgent Symptom Banner */}
      <Card className="border-amber-200 bg-amber-50/70 p-3.5 text-xs text-amber-950 dark:border-amber-900/60 dark:bg-amber-950/40 dark:text-amber-200 space-y-1">
        <p className="font-semibold flex items-center gap-1.5">
          <AlertCircle className="h-4 w-4 shrink-0" /> Medical Information Notice
        </p>
        <p>
          {advisory?.medical_disclaimer ||
            'Recommendations are informational preventive guidance only and are not a substitute for professional medical advice, diagnosis, or treatment.'}
        </p>
        <p className="font-medium">
          {advisory?.urgent_care_notice ||
            'For severe breathing difficulty, chest pain, or urgent symptoms, seek immediate emergency medical care.'}
        </p>
      </Card>

      {/* Optional User Preference Setup */}
      <Card className="p-4">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
          <div>
            <h2 className="font-display text-sm font-semibold text-ink">
              Optional Personal Exposure Preferences (All Fields Optional)
            </h2>
            <p className="text-xs text-muted">
              Sensitive disclosures are encrypted at rest and never shared in identifiable form with external LLMs.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {prefs?.configured && (
              <Button
                size="sm"
                variant="ghost"
                disabled={deleteMutation.isPending}
                onClick={() => deleteMutation.mutate()}
              >
                <Trash2 className="h-3.5 w-3.5" /> Delete Profile
              </Button>
            )}
            <Button size="sm" disabled={saveMutation.isPending} onClick={() => saveMutation.mutate()}>
              <Save className="h-3.5 w-3.5" /> {saveMutation.isPending ? 'Saving...' : 'Save Preferences'}
            </Button>
          </div>
        </div>

        {feedback && (
          <div className="mb-3 rounded-md border border-emerald-200 bg-emerald-50/70 px-3 py-2 text-xs text-emerald-900 dark:border-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-200">
            {feedback}
          </div>
        )}

        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4 text-xs">
          <div>
            <label className="block font-medium text-muted mb-1" htmlFor="health-age">
              Age Group
            </label>
            <select
              id="health-age"
              value={formState.age_group || ''}
              onChange={(e) => setFormState({ ...formState, age_group: e.target.value || null })}
              className="h-8 w-full rounded-md border border-border bg-surface px-2 text-ink"
            >
              <option value="">Prefer not to specify</option>
              <option value="child_under_12">Child (Under 12)</option>
              <option value="youth_13_17">Youth (13–17)</option>
              <option value="adult_18_64">Adult (18–64)</option>
              <option value="older_adult_65_plus">Older Adult (65+)</option>
            </select>
          </div>

          <div>
            <label className="block font-medium text-muted mb-1" htmlFor="health-commute">
              Commuting Pattern
            </label>
            <select
              id="health-commute"
              value={formState.commute_pattern || ''}
              onChange={(e) => setFormState({ ...formState, commute_pattern: e.target.value || null })}
              className="h-8 w-full rounded-md border border-border bg-surface px-2 text-ink"
            >
              <option value="">Unspecified</option>
              <option value="two_wheeler">Two-wheeler / Open Commute</option>
              <option value="public_transit">Metro / Bus / Public Transit</option>
              <option value="walking_cycling">Walking / Cycling</option>
              <option value="car_ac">Enclosed Car / Cab</option>
              <option value="remote_home">Mostly Indoors / Remote</option>
            </select>
          </div>

          <div>
            <label className="block font-medium text-muted mb-1" htmlFor="health-locality">
              Preferred Locality (Optional)
            </label>
            <input
              id="health-locality"
              type="text"
              value={formState.preferred_locality || ''}
              onChange={(e) => setFormState({ ...formState, preferred_locality: e.target.value })}
              placeholder="e.g. Rohini, T.T. Nagar"
              className="h-8 w-full rounded-md border border-border bg-surface px-2.5 text-ink"
            />
          </div>

          <div>
            <label className="block font-medium text-muted mb-1" htmlFor="health-hours">
              Typical Outdoor Hours / Day
            </label>
            <input
              id="health-hours"
              type="number"
              min={0}
              max={24}
              step={0.5}
              value={formState.typical_outdoor_hours ?? ''}
              onChange={(e) =>
                setFormState({
                  ...formState,
                  typical_outdoor_hours: e.target.value ? Number(e.target.value) : null,
                })
              }
              className="h-8 w-full rounded-md border border-border bg-surface px-2.5 text-ink"
            />
          </div>
        </div>

        <div className="mt-4">
          <p className="text-xs font-medium text-muted mb-2">Preferred Outdoor Activities</p>
          <div className="flex flex-wrap gap-2">
            {ACTIVITY_OPTIONS.map((act) => {
              const active = (formState.outdoor_activities || []).includes(act);
              return (
                <button
                  key={act}
                  type="button"
                  onClick={() => toggleActivity(act)}
                  className={`rounded-md border px-2.5 py-1 text-xs font-medium transition-colors ${
                    active
                      ? 'border-accent bg-accent/10 text-accent'
                      : 'border-border bg-surface-subtle text-muted hover:text-ink'
                  }`}
                >
                  {act}
                </button>
              );
            })}
          </div>
        </div>

        <div className="mt-4 grid gap-2 sm:grid-cols-2 lg:grid-cols-3 text-xs text-ink">
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={Boolean(formState.respiratory_sensitivity)}
              onChange={(e) => setFormState({ ...formState, respiratory_sensitivity: e.target.checked })}
            />
            Optional respiratory sensitivity
          </label>
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={Boolean(formState.asthma_or_respiratory_condition)}
              onChange={(e) => setFormState({ ...formState, asthma_or_respiratory_condition: e.target.checked })}
            />
            Voluntarily disclosed asthma / lung condition
          </label>
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={Boolean(formState.cardiovascular_sensitivity)}
              onChange={(e) => setFormState({ ...formState, cardiovascular_sensitivity: e.target.checked })}
            />
            Cardiovascular sensitivity
          </label>
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={Boolean(formState.pregnancy_disclosed)}
              onChange={(e) => setFormState({ ...formState, pregnancy_disclosed: e.target.checked })}
            />
            Pregnancy (voluntarily disclosed)
          </label>
          <label className="flex items-center gap-2 sm:col-span-2">
            <input
              type="checkbox"
              checked={Boolean(formState.llm_personalization_consent)}
              onChange={(e) => setFormState({ ...formState, llm_personalization_consent: e.target.checked })}
            />
            Allow minimal non-identifiable attributes (no PII) for optional Groq advisory synthesis
          </label>
        </div>
      </Card>

      {isLoading ? (
        <SkeletonBlock className="h-48" />
      ) : isError ? (
        <EmptyState
          title="Unable to load personalized health advisory"
          description={error instanceof ApiError ? error.message : 'Error contacting health advisory service.'}
        />
      ) : advisory ? (
        <>
          {advisory.ai_synthesis && (
            <Card className="p-4 border-accent/30 bg-accent/5 text-xs text-ink leading-relaxed whitespace-pre-wrap">
              <p className="font-semibold text-accent mb-1">AI-Synthesized Evidence Summary (Groq)</p>
              {advisory.ai_synthesis}
            </Card>
          )}

          {/* 10-Day Exposure Awareness Calendar */}
          <Card className="p-4">
            <h2 className="font-display text-sm font-semibold text-ink mb-3 flex items-center gap-1.5">
              <Calendar className="h-4 w-4 text-accent" /> 10-Day Exposure Awareness & Activity Planning ({advisory.city_name})
            </h2>
            {advisory.daily_precautions.length === 0 ? (
              <p className="text-xs text-muted">
                No validated 10-day forecast available yet for this city. Train 10-day models on the Forecast Intelligence
                page to unlock daily exposure precaution cards.
              </p>
            ) : (
              <div className="grid gap-3 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-5">
                {advisory.daily_precautions.map((day) => (
                  <div
                    key={day.valid_date}
                    className="rounded-lg border border-border bg-surface-subtle/40 p-3 flex flex-col justify-between text-xs"
                  >
                    <div>
                      <div className="flex items-center justify-between gap-1">
                        <span className="font-semibold text-ink">Day +{day.horizon_days}</span>
                        <StatusPill
                          status={
                            day.exposure_level.includes('High')
                              ? 'critical'
                              : day.exposure_level.includes('Elevated')
                              ? 'demo'
                              : 'available'
                          }
                          label={day.aqi_category || day.exposure_level.split(' ')[0]}
                        />
                      </div>
                      <p className="text-[11px] text-muted mt-0.5">{day.valid_date}</p>
                      <p className="mt-1.5 font-medium text-ink">
                        {day.aqi !== null ? `Predicted AQI: ${Math.round(day.aqi)}` : `${day.pollutant}: ${day.predicted_concentration} µg/m³`}
                      </p>
                      <ul className="mt-2 space-y-1 text-[11px] text-muted list-disc pl-3.5">
                        {day.precautions.slice(0, 2).map((p, idx) => (
                          <li key={idx}>{p}</li>
                        ))}
                      </ul>
                    </div>
                    {day.activity_guidance.length > 0 && (
                      <div className="mt-2.5 border-t border-border/70 pt-2 text-[10px] text-muted">
                        <p className="font-semibold text-ink">{day.activity_guidance[0].activity}:</p>
                        <p>{day.activity_guidance[0].recommendation}</p>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </Card>

          {/* Four Evidence-Based Pillars */}
          <div className="grid gap-4 md:grid-cols-2">
            <Card className="p-4">
              <h3 className="font-display text-sm font-semibold text-ink mb-2 flex items-center gap-1.5">
                <Home className="h-4 w-4 text-accent" /> Indoor Air Quality & Mask Guidance
              </h3>
              <ul className="space-y-1.5 text-xs text-muted list-disc pl-4">
                {advisory.indoor_air_guidance.map((g, i) => (
                  <li key={`in-${i}`}>{g}</li>
                ))}
                {advisory.mask_guidance.map((g, i) => (
                  <li key={`mk-${i}`} className="text-ink">
                    {g}
                  </li>
                ))}
              </ul>
            </Card>

            <Card className="p-4">
              <h3 className="font-display text-sm font-semibold text-ink mb-2 flex items-center gap-1.5">
                <Leaf className="h-4 w-4 text-emerald-700" /> Individual Emission Reduction Actions
              </h3>
              <p className="text-[11px] text-muted mb-2">
                Actions below reduce community emissions (distinct from personal exposure protection):
              </p>
              <ul className="space-y-1.5 text-xs text-ink list-disc pl-4">
                {advisory.emission_reduction_actions.map((a, i) => (
                  <li key={i}>{a}</li>
                ))}
              </ul>
            </Card>
          </div>

          {/* Evidence Citations */}
          <Card className="p-4">
            <h3 className="font-display text-sm font-semibold text-ink mb-2 flex items-center gap-1.5">
              <BookOpen className="h-4 w-4 text-accent" /> Verified Public Health & AQI Evidence Citations
            </h3>
            {advisory.citations.length === 0 ? (
              <p className="text-xs text-muted">No reference documents matched yet.</p>
            ) : (
              <div className="grid gap-2 md:grid-cols-2 text-xs">
                {advisory.citations.map((c, idx) => (
                  <div key={idx} className="rounded-md border border-border bg-surface-subtle/50 p-2.5">
                    <p className="font-semibold text-ink">
                      [{idx + 1}] {String(c.document_title || 'Reference')}
                    </p>
                    <p className="text-[11px] text-muted">
                      {String(c.organization || '')} {c.publication_date ? `(${String(c.publication_date)})` : ''}
                    </p>
                    {Boolean(c.source_url) && (
                      <a
                        href={String(c.source_url)}
                        target="_blank"
                        rel="noreferrer"
                        className="text-[11px] text-accent underline break-all"
                      >
                        {String(c.source_url)}
                      </a>
                    )}
                  </div>
                ))}
              </div>
            )}
          </Card>
        </>
      ) : null}
    </div>
  );
};
