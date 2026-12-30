# Local passage review

Use Python 3.12 or 3.13 from the repository root. The walkthrough runs seven fictional cases in memory and requires only Python's standard library.

```powershell
python -B -m policy_review demo
```

This exercises all review stages, including two simulated judgments and a simulated adjudication. It demonstrates a wrong population, a correct page missing an exception, a changed effective date, superseded verbatim text, one clarification, an acceptable alternative and a requirement split across passages. It cannot sign off a real case.

## Review the captured development run

A local operator holds the private folder below. It is ignored by Git and Docker. Keep a protected local backup including its SQLite database. Use an offline computer with a trusted browser profile, a private local download location and no cloud sync. No accounts or external services are needed. The operator verifies qualifications and maintains one canonical, lower-case pseudonym per person. Do not distribute the private run, logs, identity mapping, unblinded analysis or other reviewers' forms. The ledger checks distinct IDs and roles. It cannot authenticate a person's identity, ensure independence or prevent an administrator from reading local files.

**First, have the policy owner select the source versions that reviewers may use.** The operator runs the command below. Substitute the owner's assigned pseudonym for `owner-a`.

```powershell
$run = "runs/applicability/77ff239c2a61464fbbacdc0117b145ef"
python -B -m policy_review --run $run issue sources '*' owner-a inventory.json
```

Open [review.html](review.html) directly from disk. Choose `forms/inventory.json` and its companion `inventory.sources.json` in the run folder. Inspect the candidate sources and approve only the exact versions appropriate to the review. Record effective dates, superseded versions and limitations in the rationale. If the authoritative policy is absent, record the gap and leave affected references unresolved. No stored source is presumed current.

Save the response locally and place the downloaded JSON in `$run/forms`. Supply its actual filename below. Each submission requires the same pseudonym and item as issuance. Never edit the evidence portion. A new issue supersedes an unsubmitted form for that actor and stage.

```powershell
python -B -m policy_review --run $run submit '*' owner-a response-XXXXXXXX.json
python -B -m policy_review --run $run issue reference hw15 author-a reference.json
```

**Second, freeze an independent reference.** Give the reference author only the reference packet, its companion approved sources and the offline viewer. Keep the assessment, old labels, case IDs, outputs, ranks and disagreement notes out of this stage. Use neutral file names. Record population, effective date, intended action, alternatives, missing facts and disqualifying exceptions. Include each material exception as a required clause. Specify who does what, when and under which conditions. Select the exact text on each page. Reuse the clause key for multiple supporting locations. Offsets are Unicode code points into the extracted page, start inclusive and end exclusive. Preserve table structure and verify PDF extraction against the authoritative original. Disputed or unresolved references block output review. Submit the returned form with the same command pattern.

**Third, obtain independent ratings.** After the reference is frozen, issue one form per rater. Provide each person only their own packet and the offline viewer.

```powershell
python -B -m policy_review --run $run issue rating hw15 reader-a a.json
python -B -m policy_review --run $run issue rating hw15 reader-b b.json
```

The order and opaque variant keys are randomized separately. The same text can appear twice. For every excerpt assess fidelity, current version and applicability separately. Mark clause coverage across the displayed passages using one-based passage numbers. Flag material omissions, contradictions and unsupported advice. For a refusal or clarification judge that action directly. Use unknown for missing evidence. Give reasons without names. Submit each response against its own actor. An author or previously exposed rater cannot switch roles on that case.

**Finally, adjudicate.** A separate qualified reviewer sees anonymous judgments with the same passages and reference. Submit the adjudication just like the ratings. Keep unknowns when disagreement cannot be resolved.

```powershell
python -B -m policy_review --run $run issue adjudication hw15 arbiter-a arbitration.json
python -B -m policy_review --run $run audit hw15
python -B -m policy_review --run $run aggregate
```

Only the aggregate command produces shareable counts. Review small cells before disclosure. Audit is private. SQLite stores issued evidence, timestamps, links to previous revisions and response history. Reissue and resubmit to correct a judgment. Approval changes invalidate dependent references. Reference, snapshot, question, population, policy revision, coordinate, anchor or display changes invalidate prior judgments. A replacement rating invalidates its adjudication. Keep each immutable replay in its own directory. Never splice changed data into an existing run.

The exact replay, local diagnostics and case transitions are available to the operator in `cases.jsonl`, `history.json`, `diagnosis.json` and `partitions.json`. Keep these files away from reference authors and raters. The reviewed answer field uses the web client's outer whitespace trim. Each expanded source card retains its exact original text.

[Evaluation plan](PLAN.md) · [Engineering assessment](ASSESSMENT.md) · [Reproduction and checks](VERIFICATION.md)
