import { useState } from "react";
import { ArrowDown, ArrowRight, Bookmark, Check, Layers, ListChecks, MapPin, ScanSearch, Sparkles, UserRoundPen } from "lucide-react";
import { AuthDialog } from "./AuthDialog";
import { Brand } from "../ui/Brand";
import "./home.css";

const examples = [
  { title: "Software Engineering Intern", company: "Orbit Labs", location: "San Francisco, CA", score: 96,
    skills: ["Python", "React", "SQL"], reason: "Build APIs and dashboards with the tools you already use." },
  { title: "Data Science Intern", company: "Forma", location: "New York, NY", score: 89,
    skills: ["Python", "SQL"], reason: "Analyze product usage with Python and SQL. Check the statistics requirements." },
  { title: "Frontend Developer Intern", company: "Layers", location: "Remote", score: 84,
    skills: ["React", "JavaScript"], reason: "Work on a remote React team. Check the team’s time zone before applying." }
];

const steps = [
  [UserRoundPen, "Build your profile", "Import your resume or enter your skills, education and preferred roles."],
  [ScanSearch, "See why you match", "Compare each role with your profile. Check missing skills and eligibility before applying."],
  [ListChecks, "Track applications", "Save promising roles, hide the rest and mark applications as you submit them."]
];

function SampleShortlist() {
  const [active, setActive] = useState(0);
  const [saved, setSaved] = useState([]);
  return (
    <section className="preview" aria-label="Sample shortlist">
      <div className="orbits" aria-hidden="true"><i /><i /><i /><Sparkles /></div>
      <div className="example-list">
        <div className="example-heading">
          <span><Layers /> Sample shortlist</span>
          <span aria-live="polite">{saved.length ? `${saved.length} saved` : "3 matches"}</span>
        </div>
        {examples.map((job, index) => (
          <article key={job.company} className={active === index ? "selected" : ""}>
            <div className="example-row">
              <button className="example-main" aria-expanded={active === index}
                onClick={() => setActive(index === active ? -1 : index)}>
                <span className="example-logo" aria-hidden="true"><i /><i /><i /></span>
                <span>
                  <strong>{job.title}</strong>
                  <span>{job.company} <MapPin /> {job.location}</span>
                </span>
              </button>
              <button className="bookmark" aria-label={`Save ${job.title}`} aria-pressed={saved.includes(index)}
                onClick={() => setSaved((prev) => prev.includes(index) ? prev.filter((n) => n !== index) : [...prev, index])}>
                <Bookmark />
              </button>
            </div>
            {index === active && <p>{job.reason}</p>}
            <div className="example-footer">
              <strong><span style={{ "--score": job.score + "%" }} />{job.score}% match</strong>
              {index === active && job.skills.map((skill) => <span key={skill}><Check />{skill}</span>)}
            </div>
          </article>
        ))}
      </div>
    </section>
  );
}

export function PublicHome({ authMode, onOpenAuth, onCloseAuth, onAuthenticated, errorMessage }) {
  return (
    <div id="top" className="home">
      <header className="public-nav wrap">
        <Brand />
        <a href="#how">How it works</a>
        <button className="text-button" onClick={() => onOpenAuth("signIn")}>Log in</button>
        <button className="primary-action" onClick={() => onOpenAuth("signUp")}>Sign up <ArrowRight /></button>
      </header>
      {errorMessage && <p className="wrap auth-error" role="alert">{errorMessage}</p>}
      <main>
        <div className="hero wrap">
          <div className="pitch">
            <span className="kicker"><Sparkles /> Personalized internship search</span>
            <h1>Find internships<br />that <em>fit you.
              <svg viewBox="0 0 230 20" preserveAspectRatio="none" aria-hidden="true">
                <path d="M3 16Q98 -4 226 10Q130 4 36 18" />
              </svg>
            </em></h1>
            <p>Turn your skills and interests into a ranked shortlist. See why each role fits and track every application in one place.</p>
            <div className="actions">
              <button className="primary-action" onClick={() => onOpenAuth("signUp")}>
                Build my shortlist <ArrowRight />
              </button>
              <a href="#how">How it works <ArrowDown /></a>
            </div>
          </div>
          <SampleShortlist />
        </div>
        <section className="how" id="how">
          <div className="wrap">
            <h2>How it works</h2>
            <div className="steps">
              {steps.map(([Icon, label, body], i) => (
                <article key={label}>
                  <span><Icon /></span><small>0{i + 1}</small>
                  <h3>{label}</h3>
                  <p>{body}</p>
                </article>
              ))}
            </div>
          </div>
        </section>
      </main>
      {authMode && (
        <AuthDialog key={authMode} initialMode={authMode} onClose={onCloseAuth} onAuthenticated={onAuthenticated} />
      )}
    </div>
  );
}
