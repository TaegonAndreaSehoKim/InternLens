import { X } from "lucide-react";
import { displayLabel } from "../format";
import { projectKey } from "./profileForm";

export function ProjectDetails({ project }) {
  return (
    <>
      <p className="project-excerpt">{project.text}</p>
      {project.skills.length > 0 && (
        <div className="tags">{project.skills.map((skill) => <span key={skill}>{displayLabel(skill)}</span>)}</div>
      )}
    </>
  );
}

export function ProjectList({ projects, onRemove }) {
  if (!projects?.length) return null;
  return (
    <section className="project-list" aria-label="Selected projects">
      <h3>Selected projects <small>({projects.length})</small></h3>
      {onRemove && <p>Save your profile before reloading to keep project changes.</p>}
      {projects.map((project) => (
        <div className="project-row" key={projectKey(project)}>
          <details>
            <summary>{project.title}</summary>
            <ProjectDetails project={project} />
          </details>
          {onRemove && (
            <button type="button" aria-label={`Remove project ${project.title}`} onClick={() => onRemove(project)}>
              <X /> Remove
            </button>
          )}
        </div>
      ))}
    </section>
  );
}
