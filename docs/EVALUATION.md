# Evaluation plan

This plan supports the *Testing and Evaluation* stage (Week 4) of the methodology.

## Test systems

Use the four built-in examples (attendance, e-commerce checkout, clinic booking, online exam)
plus at least two systems the evaluator knows well.

## Procedure

1. Generate 15 cases per system with each available provider (e.g. Gemini, Groq, Ollama, and
   Demo mode as a baseline).
2. Two reviewers independently rate every case from 1 to 5 on each criterion below. They record
   the rating in the **Reviewer notes** column and set **Status** to Approved or Rejected.
3. Export the CSV files and aggregate them with pandas.

| Criterion | Question |
|-----------|----------|
| Relevance | Does this edge case actually apply to the described system? |
| Clarity | Could a tester run it from the steps alone? |
| Correctness | Is the expected result the right behaviour? |
| Usefulness | Would it plausibly find a real defect? |
| Risk agreement | Do you agree with the assigned risk level (yes/no)? |

## Metrics

- Mean score per criterion, per provider
- **Acceptance rate**: share of cases marked Approved
- **Duplicate rate**: duplicates removed ÷ cases generated (shown in the validation notes)
- **Category coverage**: number of distinct categories per run
- **Risk agreement**: share of cases where reviewers agreed with the rubric level
- Cohen's κ between the two reviewers (inter-rater reliability)
- Generation time and failure/repair rate per provider
