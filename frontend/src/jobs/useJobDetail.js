import { useEffect, useRef, useState } from "react";
import { friendlyErrorMessage } from "../apiClient";

export function useJobDetail(api) {
  const [selected, setSelected] = useState(null);
  const [opened, setOpened] = useState(new Set());
  const request = useRef(null);

  useEffect(() => () => request.current?.abort(), []);

  function close() {
    request.current?.abort();
    setSelected(null);
  }

  async function open(job) {
    request.current?.abort();
    const controller = new AbortController();
    request.current = controller;
    const { signal } = controller;
    setSelected({ summaryJob: job, status: { loading: true } });
    try {
      const detail = await api(`/jobs/${encodeURIComponent(job.job_id)}`, { signal });
      if (!signal.aborted) setSelected({ detail, summaryJob: job, status: {} });
    } catch (error) {
      if (!signal.aborted) {
        setSelected({ summaryJob: job, status: { error: friendlyErrorMessage(error) } });
      }
    }
  }

  function markOpened(id) {
    setOpened((ids) => new Set(ids).add(id));
  }

  return { open, close, selected, opened, markOpened };
}
