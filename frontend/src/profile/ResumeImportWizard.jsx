import { useEffect, useRef, useState } from "react";
import {
  ArrowLeft, ArrowRight, Check, ClipboardCheck, FolderOpen, GraduationCap,
  Layers, LockKeyhole, Minus, Target, X
} from "lucide-react";
import { Brand } from "../ui/Brand.jsx";
import { EducationStep } from "./EducationStep.jsx";
import { SkillsStep } from "./SkillsStep.jsx";
import { ExperienceStep } from "./ExperienceStep.jsx";
import { GoalsStep } from "./GoalsStep.jsx";
import { ImportSummary } from "./ImportSummary.jsx";
import { reviewSteps, stepChanges } from "./importReview.js";
import { profileQuality } from "./profileForm.js";
import "./importWizard.css";

const pages = {
  education: {
    icon: GraduationCap, content: EducationStep,
    hint: "Check your education details. If a value differs, your current entry stays until you change it."
  },
  skills: {
    icon: Layers, content: SkillsStep,
    hint: "Choose the skills you want to add. High-confidence matches start selected."
  },
  experience: {
    icon: FolderOpen, content: ExperienceStep,
    hint: "Check project descriptions and skills. Edit or deselect any entries that need work."
  },
  goals: {
    icon: Target, content: GoalsStep,
    hint: "Select any preferences you want to change. Leave the rest unchecked."
  }
};

function Progress({ steps, index, isNew }) {
  return (
    <aside className="wi-progress" aria-label="Import progress">
      <strong>{isNew ? "New profile" : "Update profile"}</strong>
      <ol>
        {[...steps, { id: "review", title: "Review changes" }].map((step, i) => (
          <li key={step.id} aria-current={i === index ? "step" : undefined}
            data-status={i < index ? step.skipped ? "skipped" : "done" : undefined}>
            <span className="wi-number" aria-hidden="true">
              {i < index ? step.skipped ? <Minus /> : <Check /> : i + 1}
            </span>
            <span className="wi-step-label">{step.title}</span>
            {i < index && step.skipped && <small>Skipped</small>}
          </li>
        ))}
      </ol>
      <p><LockKeyhole aria-hidden="true" />Save at the end to keep your selections. Reloading clears this review.</p>
    </aside>
  );
}

export function ResumeImportWizard({ review, base, profileState, catalog, busy, saveError, onSave, onCancel }) {
  const [steps, setSteps] = useState(() => reviewSteps(base, review.suggestions));
  const [index, setIndex] = useState(0);
  const [beforeEdit, setBeforeEdit] = useState(null);
  const top = useRef(null);
  const heading = useRef(null);
  const step = steps[index];
  const isReview = !step;
  const nextIsReview = beforeEdit || index === steps.length - 1;
  const changes = isReview ? Object.assign({}, ...steps.map((item) => stepChanges(base, item))) : {};
  const hasChanges = Object.keys(changes).length > 0;
  const updated = { ...base, ...changes };
  const { icon: Icon, content: Content, hint } = pages[step?.id] ?? { icon: ClipboardCheck };
  const error = step ? step.error?.(base, step.value)
    : hasChanges && !profileQuality(updated).isReady
      ? "Some profile fields are invalid. Check your availability, target term and experience before saving."
      : "";
  const stepHint = step?.id === "experience" && !step.value.projects.length
    ? "Use the resume estimate or enter the number of years yourself." : hint;
  const reviewHint = !steps.length ? "We found no new details to add. You can edit your profile directly."
    : hasChanges ? "Check what you’re adding or changing. All other profile details will stay as they are."
      : "No changes selected. Edit a section to include it, or return to your profile.";

  useEffect(() => {
    top.current?.scrollIntoView?.({ block: "start" });
    heading.current?.focus({ preventScroll: true });
  }, [index]);

  function updateStep(next) {
    setSteps((items) => items.map((item, i) => i === index ? next : item));
  }

  function advance(skipped) {
    updateStep({ ...step, skipped });
    setIndex(nextIsReview ? steps.length : index + 1);
    setBeforeEdit(null);
  }

  function back() {
    if (beforeEdit) {
      updateStep(beforeEdit);
      setBeforeEdit(null);
      setIndex(steps.length);
    } else {
      setIndex(index - 1);
    }
  }

  function edit(i) {
    setBeforeEdit(steps[i]);
    setIndex(i);
  }

  return (
    <div id="top" className="wi" ref={top}>
      <header className="wi-header">
        <div className="wi-wrap">
          <Brand />
          <span>Resume import</span>
          <button type="button" disabled={busy} onClick={onCancel}><X aria-hidden="true" /> Cancel import</button>
        </div>
      </header>
      <main className="wi-wrap wi-layout">
        <Progress steps={steps} index={index} isNew={profileState === "draft"} />
        <article className="wi-card">
          <div className="wi-body">
            <div className="wi-intro">
              <div className="wi-icon"><Icon aria-hidden="true" /></div>
              <div>
                <span>Step {index + 1} of {steps.length + 1}</span>
                <h1 tabIndex={-1} ref={heading}>{step?.title ?? (steps.length ? "Review changes" : "No new details")}</h1>
              </div>
            </div>
            <p className="wi-hint">{isReview ? reviewHint : stepHint}</p>
            {isReview ? (
              <>
                {hasChanges && profileState === "changed" && (
                  <p className="notice">Saving also includes edits you made in the profile form before this import.</p>
                )}
                <ImportSummary {...{ steps, base, busy }} warnings={review.warnings ?? []} onEdit={edit} />
              </>
            ) : (
              <Content key={step.id} {...{ base, catalog }} value={step.value} suggestions={step.suggestions}
                onChange={(value) => updateStep({ ...step, value })} />
            )}
          </div>
          <footer className="wi-footer">
            {(error || (isReview && saveError)) && <p role="alert">{error || saveError}</p>}
            <div className="wi-actions">
              {(index > 0 || beforeEdit) && (
                <button type="button" className="wi-back" onClick={back} disabled={busy}><ArrowLeft aria-hidden="true" /> {beforeEdit ? "Cancel edit" : "Back"}</button>
              )}
              <div className="wi-next" key={isReview ? "save" : "next"}>
                {isReview ? (
                  <button type="button" className="primary-action" disabled={busy || Boolean(error)}
                    onClick={() => hasChanges ? onSave(updated) : onCancel()}>
                    {hasChanges && <Check aria-hidden="true" />}
                    {hasChanges ? busy ? "Saving…" : "Save profile" : "Return to profile"}
                  </button>
                ) : (
                  <>
                    <button type="button" className="wi-link" onClick={() => advance(true)} disabled={busy}>Skip step</button>
                    <button type="button" className="primary-action" onClick={() => advance(false)}
                      disabled={busy || Boolean(error)}>
                      {beforeEdit ? "Apply edits" : nextIsReview ? "Review changes" : "Continue"} <ArrowRight aria-hidden="true" />
                    </button>
                  </>
                )}
              </div>
            </div>
          </footer>
        </article>
      </main>
    </div>
  );
}
