# Retrieval evaluation

9 labelled queries plus 1 negative control.

## BAAI/bge-small-en-v1.5

| Scope | k | hit rate | MRR |
| --- | ---: | ---: | ---: |
| all | 3 | 0.67 | 0.63 |
| primary-only | 3 | 0.56 | 0.51 |
| all | 5 | 0.78 | 0.63 |
| primary-only | 5 | 0.67 | 0.51 |
| all | 10 | 0.89 | 0.63 |
| primary-only | 10 | 0.67 | 0.51 |

Negative control top cosine: 0.443 (lower is better)

### Per-query first gold rank (bge, all sources)

| Query | rank |
| --- | ---: |
| Q1 | 3 |
| Q2 | 1 |
| Q3 | 1 |
| Q4 | 10 |
| Q5 | 1 |
| Q6 | 68 |
| Q6b | 5 |
| Q7 | 1 |
| Q8 | 1 |

## sentence-transformers/all-MiniLM-L6-v2

| Scope | k | hit rate | MRR |
| --- | ---: | ---: | ---: |
| all | 3 | 0.44 | 0.45 |
| primary-only | 3 | 0.44 | 0.42 |
| all | 5 | 0.56 | 0.45 |
| primary-only | 5 | 0.56 | 0.42 |
| all | 10 | 0.67 | 0.45 |
| primary-only | 10 | 0.56 | 0.42 |

Negative control top cosine: 0.179 (lower is better)
