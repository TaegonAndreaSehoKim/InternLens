import { useEffect, useMemo, useRef, useState } from "react";
import { addCsvItems, defaultProfile, draftFields, profilePayload, profileQuality, profileToForm } from "./profileForm";
import {
  acceptRemainingSuggestions, applyResumeSuggestionToForm, prepareReview, remainingPreferences, removeResumeSuggestion
} from "./resume";

function useCatalog(api, enabled) {
  const [catalog, setCatalog] = useState(null);
  useEffect(() => {
    if (!enabled) return;
    const controller = new AbortController();
    api("/catalog", { signal: controller.signal })
      .then((data) => {
        if (!controller.signal.aborted) {
          setCatalog({ roles: data.roles.map((role) => role.label), skills: data.skills });
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) setCatalog({ unavailable: true });
      });
    return () => controller.abort();
  }, [api, enabled]);
  return catalog;
}

export function useProfile(api, storedState, runTask, loadDashboard, setProfileStatus) {
  const [form, setForm] = useState(() => ({
    ...defaultProfile,
    ...(!storedState.form && import.meta.env.VITE_RANKING_V4 === "true" ? { ranking_version: "v4" } : {}),
    ...storedState.form
  }));
  const v4 = form.ranking_version === "v4";
  const catalog = useCatalog(api, v4);
  const uploadId = useRef(0);
  const [savedProfileForm, setSavedProfileForm] = useState(null);
  const draft = useMemo(() => draftFields(form, savedProfileForm), [form, savedProfileForm]);
  const [resumeImport, setResumeImport] = useState(null);
  const [profileEditorOpen, setProfileEditorOpen] = useState(false);
  const quality = profileQuality(form);
  const profileState = savedProfileForm
    ? JSON.stringify(form) === JSON.stringify(savedProfileForm) ? "saved" : "changed"
    : "draft";
  const showProfileEditor = profileState !== "saved" || profileEditorOpen || Boolean(resumeImport);

  function restoreProfile(profile) {
    const saved = profileToForm(profile);
    setSavedProfileForm(saved);
    // A saved server profile must not overwrite an unsaved draft after a reload.
    setForm(storedState.dirty && storedState.form ? { ...saved, ...draftFields(storedState.form) } : saved);
  }

  function discard() {
    setForm(savedProfileForm);
    setProfileEditorOpen(false);
    setProfileStatus(null);
    setResumeImport(null);
  }

  async function persistProfile() {
    const payload = profilePayload(form);
    const savedProfile = await api("/me/profile", {
      method: "PUT",
      body: JSON.stringify(payload)
    });
    const savedForm = profileToForm(savedProfile);
    setForm(savedForm);
    setSavedProfileForm(savedForm);
    setProfileEditorOpen(false);
    setResumeImport(null);
    try {
      await loadDashboard();
    } catch (error) {
      setProfileEditorOpen(true);
      throw new Error(`Profile saved. Could not load the dashboard. ${error.message}`, { cause: error });
    }
  }

  function saveProfile() {
    return runTask(persistProfile, { successMessage: "Profile saved. Dashboard is ready." });
  }

  async function uploadResume(file) {
    if (!file) {
      return;
    }
    const formData = new FormData();
    formData.append("file", file);
    await runTask(async () => {
      const data = await api(v4 ? "/me/profile/resume?version=v4" : "/me/profile/resume", {
        method: "POST",
        body: formData
      });
      setResumeImport({
        id: ++uploadId.current,
        ...prepareReview(data, form.projects),
        canReplaceRoles: Boolean(form.preferred_roles.trim())
      });
      setProfileEditorOpen(true);
      setProfileStatus({
        type: "success",
        message: data.warnings?.length
          ? `Review suggestions before saving. ${data.warnings[0]}`
          : "Resume ready. Review the suggestions and add the ones that look right."
      });
    });
  }

  function acceptResumeSuggestion(groupKey, suggestion) {
    setForm((current) => applyResumeSuggestionToForm(current, suggestion));
    setResumeImport((current) => removeResumeSuggestion(current, groupKey, suggestion));
  }

  function skipResumeSuggestion(groupKey, suggestion) {
    setResumeImport((current) => removeResumeSuggestion(current, groupKey, suggestion));
  }

  function replaceResumeRoles() {
    const roles = (resumeImport?.suggestions.preferred_roles ?? []).map((item) => item.value);
    const selected = addCsvItems("", roles);
    if (!selected) return;
    setForm((current) => ({ ...current, preferred_roles: selected }));
    setResumeImport((current) => ({
      ...current, suggestions: { ...current.suggestions, preferred_roles: [] }
    }));
    setProfileStatus({ type: "success", message: "Target roles replaced in your draft. Save your profile to keep the changes." });
  }

  function selectResumeRoles(mode, roles) {
    if (mode !== "keep" && roles.length) {
      setForm((current) => ({
        ...current,
        preferred_roles: addCsvItems(mode === "replace" ? "" : current.preferred_roles, roles)
      }));
    }
    setResumeImport((current) => ({
      ...current, suggestions: { ...current.suggestions, preferred_roles: [] }
    }));
    setProfileStatus({ type: "success", message: mode === "keep"
      ? "Search preferences kept." : "Search goals updated. Save your profile to use them." });
  }

  function acceptAllResumeSuggestions() {
    if (!resumeImport) {
      return;
    }
    setForm((current) => acceptRemainingSuggestions(current, resumeImport));
    const remaining = v4 ? remainingPreferences(resumeImport) : null;
    setResumeImport(remaining);
    setProfileStatus({ type: "success", message: remaining
      ? "Profile details added. Choose which search preferences to change."
      : "Resume suggestions added. Review and save the profile." });
  }

  function dismissResumeImport() {
    setResumeImport(null);
  }

  function addSkillToProfile(skill) {
    setForm((current) => ({
      ...current,
      extracted_skills: addCsvItems(current.extracted_skills, [skill])
    }));
    setProfileEditorOpen(true);
    setProfileStatus({
      type: "success",
      message: `Added ${skill} to profile skills. Save changes before running a new shortlist.`
    });
  }

  return {
    form, draft, profileState, quality, restoreProfile, addSkillToProfile, showProfileEditor,
    panel: {
      form, setForm, profileState, quality, resumeImport, catalog, isEditing: showProfileEditor,
      onEditProfile: () => setProfileEditorOpen(true),
      onCancel: discard,
      onSubmit: saveProfile,
      onResumeUpload: uploadResume,
      onResumeAcceptAll: acceptAllResumeSuggestions,
      onResumeAcceptSuggestion: acceptResumeSuggestion,
      onResumeSkipSuggestion: skipResumeSuggestion,
      onResumeReplaceRoles: resumeImport?.canReplaceRoles ? replaceResumeRoles : undefined,
      onResumeSelectRoles: selectResumeRoles,
      onResumeDismiss: dismissResumeImport
    }
  };
}
