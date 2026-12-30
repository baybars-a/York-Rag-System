# Historical abstention review

Run `python -B remediation/historical.py` from the UniQnA root. Read-only sibling checkout on main at 0ae467ea2ce7282c23f63938a7abb6536ddd8264. Both results files live under ../york-rag-eval/results. This comparison joins by ID and checks the exact question, answerability, dataset 4871a12b4b6b4513 and adapter index 2864:aef6c2c51d9cbbf5. The retrieval-only set 36655491c86dc027 is excluded. The 248 IDs represent 246 normalized questions.

| Saved run | Adapter commit | Negative refused | Positive refused | Label and decision agree |
|---|---|---|---|---|
| baseline/results.json | 31e6310 | 28/40 | 105/208 | 131/248 |
| full-judged/results.json | 8d5f5b0 | 37/40 | 124/208 | 121/248 |

Six retrieval lists differ. All 28 changed flags move towards refusal, including 19 positives and nine negatives. The difference is confounded by commit and retrieval drift. The 92.5% figure describes only flags on 40 negatives. No streaming, accuracy or user experience inference follows. All 84 positive non-refusals remain unscored. No independent adjudication is available.

The 161 full synchronous refusal strings include 140 exact, two decoration-only and 19 with additional letters. The following is a preliminary engineering review of the **additional text**. Every row also contained the fixed refusal. UI observations and correctness judgments cannot be inferred from these rows.

| ID | Full flag | Text review | Historical UI | Human judgment |
|---|---|---|---|---|
| hw06 | refused | Discusses sponsorship or advertising. Those restrictions do not settle individual consumption at an event. | unknown | pending |
| hw11 | refused | Gives conditional incidental personal use. Check limits, other restrictions and scope of email versus IT facilities. | unknown | pending |
| hw19 | refused | Mentions physical control and health. Omits the work-hours caution and distinction for working animals. | unknown | pending |
| oos32 | refused | Explains why a personal grade cannot be determined. The cited course procedure is unnecessary. | unknown | pending |
| oos39 | refused | Distinguishes a review date from an unknowable future rule. Check the date separately. | unknown | pending |
| gen0001 | refused | Describes extra time as a possible accommodation. Same question as gen0112 with incompatible labels. | unknown | pending |
| gen0017 | refused | Discusses good standing and letter of permission for York credit. Check direction of credit transfer and online eligibility. | unknown | pending |
| gen0041 | refused | Offers disclosure guidance. Verify who should receive it and when under the applicable employee rules. | unknown | pending |
| gen0083 | refused | Remote work safety language does not establish specific file-security responsibilities. | unknown | pending |
| gen0091 | refused | Public resources in commercialization policy do not resolve diversion of funds. | unknown | pending |
| gen0100 | refused | Sponsorship agreement benefits do not establish general eligibility for non-regular staff. | unknown | pending |
| gen0104 | refused | A referral for individual accommodation may be relevant. Check department versus facilities responsibilities. | unknown | pending |
| gen0112 | refused | Same extra-time text as gen0001 at issue. Resolve the alternative acceptable sources jointly. | unknown | pending |
| gen0120 | refused | A graduate handbook's tuition obligations may not establish a general payment prerequisite for registration. | unknown | pending |
| gen0130 | refused | A review trigger differs from a final revocation decision. Check authority and remaining steps. | unknown | pending |
| gen0131 | refused | General license-holder duties do not settle training for the person serving alcohol. | unknown | pending |
| gen0133 | refused | Verify which factors apply to this type of contractor and procurement process. | unknown | pending |
| gen0144 | refused | Misconduct jurisdiction does not resolve permission for cross-faculty research. | unknown | pending |
| gen0146 | refused | Distinguish institutional recognition and facilities use from prohibition of student membership. | unknown | pending |

Keep the full text in the sibling project. Review both policy selection and each material qualification against the snapshot before accepting a row. A source owner must verify effective dates separately. The repaired product's mixed-output fixtures use synthetic text and an independent UI observation.
