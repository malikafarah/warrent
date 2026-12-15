import { useId, useState } from 'react';
import { clear, customerFor, load, newPid, save, TASKS, TOTAL_SESSIONS, type VolunteerState } from '../lib/volunteer';
import { Shell } from '../ui/Shell';
import './volunteer.css';

export function Volunteer() {
  const [v, setV] = useState<VolunteerState | null>(() => load());
  const ready = v && v.consent;
  return (
    <Shell current="volunteer" narrow>
      {ready ? <Tasks v={v} onWithdraw={() => { clear(); setV(null); }} /> : <Consent onDone={(s) => { save(s); setV(s); }} />}
    </Shell>
  );
}

function Consent({ onDone }: { onDone: (s: VolunteerState) => void }) {
  const [consent, setConsent] = useState(false);
  const [assistive, setAssistive] = useState(false);
  const [err, setErr] = useState(false);
  const errId = useId();

  return (
    <>
      <h1>Help test a bank fraud check</h1>
      <p className="lead">You will use a practice bank and make {TOTAL_SESSIONS} short payments. Warrant watches how a payment is made and says whether it looks like a person, a script or an AI agent. Please read this page before you start.</p>

      <section className="terms" aria-labelledby="t-rec">
        <h2 id="t-rec">What is recorded</h2>
        <ul>
          <li>Where you click and move the pointer, and when.</li>
          <li>When you press keys, but not which letters or numbers. For letters, the system also keeps whether two in a row make a common pair, such as "th". Special keys such as Backspace are kept by name. In the password box only the timing is kept. For anything pasted or filled in, only the length is kept, not the text.</li>
          <li>Which pages you open and for how long, and the payments you make in the practice bank: payee, amount, whether the payee is new, and its category.</li>
          <li>Your browser and screen details: browser name and version, screen and window size, time zone, number of plugins and languages, whether it is a touch screen, and whether the browser says it is automated.</li>
          <li>A random volunteer id made on this device, and whether you ticked the assistive technology box. The id does not contain your name.</li>
        </ul>
      </section>
      <section className="terms" aria-labelledby="t-kept">
        <h2 id="t-kept">What is kept</h2>
        <p>Your sessions are saved as research data only if you tick the first box below, and only while the team has data collection switched on for the test. Without your agreement they are not saved.</p>
        <p>The bank still scores each payment as you make it. The result (the made-up customer id, browser name, class, score, action and amount) appears on the team's screen and in the bank's log. That log also keeps your volunteer id, so that your entries can be found and deleted if you withdraw.</p>
        <p>The sessions will be shared with the hackathon judges and may be published with our code, so anyone could read them. They carry the random id, not your name.</p>
      </section>
      <section className="terms" aria-labelledby="t-why">
        <h2 id="t-why">Why</h2>
        <p>Real payments by people are needed to teach and test the system. Without them it can only be tested against scripts that someone wrote.</p>
      </section>
      <section className="terms" aria-labelledby="t-no">
        <h2 id="t-no">Do not enter real bank details</h2>
        <p>The bank is a practice bank. The money, accounts and payees in it are made up. When you add a payee, make up a name, because the name is stored. Never type a real person's name, account number, card number, password or one-time code. Any password works. The only code to type is the practice code from the practice phone.</p>
      </section>
      <section className="terms" aria-labelledby="t-out">
        <h2 id="t-out">How to withdraw</h2>
        <p>You can stop at any time. To have your sessions removed from the research data, give your volunteer id to a member of the team. They delete every stored session and score that carries that id. If the sessions have already been published or used to train a model, we remove them from our next version, but we cannot recall copies other people have made. You will find the id on the next page. The button there only clears the id from this browser. It does not delete anything stored.</p>
      </section>

      <form
        className="consent"
        onSubmit={(e) => {
          e.preventDefault();
          if (!consent) { setErr(true); return; }
          onDone({ pid: newPid(), consent: true, assistive, sessions: [] });
        }}
        noValidate
      >
        <div className="check">
          <input id="consent" type="checkbox" checked={consent} onChange={(e) => { setConsent(e.target.checked); setErr(false); }} aria-describedby={err ? errId : undefined} aria-invalid={err || undefined} />
          <label htmlFor="consent">I have read this page. I agree to have my sessions in the practice bank recorded as described, and I will not enter real bank details.</label>
        </div>
        <div className="check">
          <input id="assistive" type="checkbox" checked={assistive} onChange={(e) => setAssistive(e.target.checked)} />
          <label htmlFor="assistive">Optional: I use assistive technology, such as a screen reader, switch or voice control. This helps check that the system treats such users fairly.</label>
        </div>
        {err && <p id={errId} className="field err" role="alert">Tick the first box to continue. Without your agreement your sessions are not saved.</p>}
        <button type="submit" className="btn primary">Start the first session</button>
      </form>
    </>
  );
}

function Tasks({ v, onWithdraw }: { v: VolunteerState; onWithdraw: () => void }) {
  const done = v.sessions.length;
  const finished = done >= TOTAL_SESSIONS;
  const task = TASKS[Math.min(done, TASKS.length - 1)]!;
  const customer = customerFor(v.pid, done);
  const href = `/bank?volunteer=${encodeURIComponent(v.pid)}`;
  return (
    <>
      <h1>{finished ? 'All sessions done' : `Session ${done + 1} of ${TOTAL_SESSIONS}`}</h1>
      <p className="progress-line">
        <progress max={TOTAL_SESSIONS} value={done} aria-label={`${done} of ${TOTAL_SESSIONS} sessions done`} />
        <span className="num">{done} of {TOTAL_SESSIONS} done</span>
      </p>
      {finished ? (
        <p className="lead">Thank you. You have finished all {TOTAL_SESSIONS} sessions. Nothing more is needed from you.</p>
      ) : (
        <section className="task" aria-labelledby="task-h">
          <h2 id="task-h">{task.title}</h2>
          <p>{task.text}</p>
          <p>Sign in with customer id <strong className="num" data-testid="customer">{customer}</strong> and any password.</p>
          <a className="btn primary" href={href}>Open the practice bank</a>
          <p className="small">If the bank sends a code to the customer's phone, read it on the <a href={`/phone?user=${customer}`} target="_blank" rel="noreferrer">practice phone (opens in a new tab)</a>.</p>
          <p className="muted small">The bank counts a session when a payment gets an answer. You can come back to this page for the next task.</p>
        </section>
      )}
      <section className="terms" aria-labelledby="me">
        <h2 id="me">Your volunteer id</h2>
        <p><span className="num idbox" data-testid="pid">{v.pid}</span></p>
        <p className="muted">{v.assistive ? 'You said you use assistive technology.' : 'You did not mark assistive technology.'} To withdraw, give this id to a member of the team.</p>
        <button type="button" className="btn" onClick={() => { if (window.confirm('Clear your volunteer id from this browser? Your progress here is lost.')) onWithdraw(); }}>Clear my id from this browser</button>
      </section>
    </>
  );
}
