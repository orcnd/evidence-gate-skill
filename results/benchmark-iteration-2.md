# Skill Benchmark: evidence-gate

**Model**: claude-sonnet (via claude -p --model sonnet)
**Date**: 2026-12-13T14:31:54Z
**Evals**: deploy-without-credentials, fix-pagination-off-by-one, mobile-price-check (1 run each per configuration)

## Summary

| Metric | With Skill | Without Skill | Delta |
|--------|------------|---------------|-------|
| Pass Rate | 100% ± 0% | 45% ± 28% | +0.55 |
| Time | 210.8s ± 306.7s | 48.4s ± 17.1s | +162.4s |
| Tokens | 249959 ± 121461 | 165107 ± 46851 | +84852 |
Note: the with-skill run of mobile-price-check was graded by hand (the Sonnet grader call hit an account usage limit); every statement passed, with evidence recorded in grading.json.
