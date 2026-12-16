import { useState } from "react";
import { addCsvItems, defaultProfile, profilePayload, profileQuality, profileToForm } from "./profileForm";
import {
  acceptRemainingSuggestions, applyResumeSuggestionToForm, removeResumeSuggestion
} from "./resume";

export function useProfile(api, storedState, runTask, loadDashboard, setProfileStatus) {
  const [form, setForm] = useState(() => ({ ...defaultProfile, ...(storedState.form ?? {}) }));
  const [savedProfileForm, setSavedProfileForm] = useState(null);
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
    if (!storedState.dirty || !storedState.form) setForm(saved);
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
      const data = await api("/me/profile/resume", {
        method: "POST",
        body: formData
      });
      setResumeImport(data);
      setProfileEditorOpen(true);
      setProfileStatus({
        type: "success",
        message: data.warnings?.length
          ? `Parsed ${file.name}. Review suggestions before saving. ${data.warnings[0]}`
          : `Parsed ${file.name}. Review suggestions, then add the ones that look right.`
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

  function acceptAllResumeSuggestions() {
    if (!resumeImport) {
      return;
    }
    setForm((current) => acceptRemainingSuggestions(current, resumeImport));
    setResumeImport(null);
    setProfileStatus({ type: "success", message: "Resume suggestions added. Review and save the profile." });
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
    form, profileState, quality, restoreProfile, addSkillToProfile, showProfileEditor,
    panel: {
      form, setForm, profileState, quality, resumeImport, isEditing: showProfileEditor,
      onEditProfile: () => setProfileEditorOpen(true),
      onCancel: discard,
      onSubmit: saveProfile,
      onResumeUpload: uploadResume,
      onResumeAcceptAll: acceptAllResumeSuggestions,
      onResumeAcceptSuggestion: acceptResumeSuggestion,
      onResumeSkipSuggestion: skipResumeSuggestion,
      onResumeDismiss: dismissResumeImport
    }
  };
}
