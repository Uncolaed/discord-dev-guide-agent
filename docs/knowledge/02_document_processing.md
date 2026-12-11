# MDX processing and chunking

**Purpose:** Cleaning, tokenization, chunking methods, sliding-window math, metadata, and security failure.  
**Relevant concepts:** mdx processing and chunking.  
**Read when:** working on M1–M3; use only the relevant section.  
**Related milestones:** M1–M3.  

> Background notes on the concepts this project uses. Current requirements and decisions live in the README.

## 4. MDX intake, cleaning, and tokenization

MDX combines Markdown with JSX components. An input may contain YAML frontmatter, `import` statements, headings, prose, JSX wrappers, fenced code, links, and image references. The aim is to preserve instructions and source structure while removing presentation noise. Cleaning changes embeddings because generally \(f(\text{raw text})\neq f(\text{clean text})\). Over-cleaning can delete the answer, especially from code blocks or component children.

| Element | Proposed handling | Reason / check |
| --- | --- | --- |
| YAML frontmatter | Extract useful fields such as title/description into metadata | Keep meaning and provenance without embedding boilerplate. |
| Imports and purely presentational JSX | Remove wrapper syntax | Avoid search noise. |
| Text inside components | Preserve in reading order | A component may contain essential steps or warnings. |
| Headings | Preserve and record hierarchy | Supply topic context to detached chunks. |
| Fenced code and inline code | Preserve faithfully | Developer instructions often depend on exact code. |
| Links and relative URLs | Preserve link text and normalize/store targets | Support source attribution and usable references. |
| Image references | Extract source, alt text, and document position | Needed for later multimodal evaluation. |
| Whitespace | Normalize without joining words, headings, or code | Avoid both token waste and corrupted syntax. |

The earlier teaching example showed frontmatter and a `<Card>` wrapper removed while its instructional text remained. Its displayed cleaned result accidentally joined a heading to the next sentence; implementation should preserve a newline or equivalent boundary.

Tokenization maps text → tokens → token IDs. A token may be a word, subword, punctuation mark, or other sequence depending on the tokenizer. Token IDs are vocabulary identifiers, **not semantic embeddings**; adjacent IDs do not imply related meanings. Use the selected embedding model's actual tokenizer when enforcing token limits. Character counts are only a proxy.

## 5. Chunking methods and trade-offs

Chunking divides long documents into retrievable passages, each with its own embedding. Small chunks improve topical focus but can lose context. Large chunks retain context but mix subjects and may exceed model limits.

| Method | Rule | Benefit | Main risk |
| --- | --- | --- | --- |
| Fixed size | Split every \(C\) tokens/characters | Simple and predictable | Cuts sentences, code, or safety instructions across boundaries. |
| Sliding window | Fixed-size chunks with \(O\) tokens of overlap | Restores some boundary context | Duplicates text, storage, and embedding work. |
| Recursive | Try section/paragraph/line/sentence boundaries, then smaller units if needed | Preserves natural units within a cap | Separator rules may mishandle MDX/code. |
| Structure-aware | Split by document headings/components and carry heading ancestry | Keeps related sections and provenance together | Large sections still need a size policy. |
| Semantic | Embed neighboring units and split near large semantic shifts | Can find topic changes without headings | More compute; model/threshold sensitive. |

For semantic chunking, one illustrative boundary metric is \(d_i=1-\cos(\vec v_i,\vec v_{i+1})\); split where \(d_i>\tau\). The earlier lesson's invented distances were 0.12, 0.18, **0.83**, 0.21, 0.14; with \(\tau=0.5\), the boundary is between sentences 3 and 4. This is a teaching example, not measured Discord data.

### Sliding-window math and worked examples

Let \(N\) be document tokens, \(C\) maximum chunk tokens, \(O\) overlap, and stride \(S=C-O\). Require \(C>0\) and \(0\le O<C\). For \(N>0\), allowing a shorter final chunk:

\[
K=\max\left(1,\left\lceil\frac{N-C}{C-O}\right\rceil+1\right),\qquad S=C-O.
\]

Define \(K=0\) for an empty document. Chunk \(i\), zero-indexed, covers token positions \(iS+1\) through \(\min(iS+C,N)\), inclusive. The formula assumes the algorithm stops once the document end is covered; a different policy that always emits another trailing window may yield a different count.

**Example A from Stage 3:** \(N=2000,C=500,O=100\). Then \(S=400\) and \(K=\lceil(2000-500)/400\rceil+1=5\). Windows are 1–500, 401–900, 801–1300, 1201–1700, 1601–2000. The last has 400 tokens. Total tokens sent for embedding are \(500+500+500+500+400=2400\); 400 are duplicates, or 20% of the original length.

**Example B:** \(N=1000,C=300,O=50\). Then \(S=250\), \(K=\lceil700/250\rceil+1=4\), and windows are 1–300, 251–550, 501–800, 751–1000. The final window has 250 tokens. Total embedded tokens are 1,150; duplicated tokens are 150, or 15% of the original length. These counts describe exact fixed windows, not a structure-aware splitter whose boundaries vary.

## 6. Metadata and source traceability

Each text chunk should carry stable origin data. A proposed record is:

```json
{
  "chunk_id": "activities_004",
  "source_path": "developers/activities/networking.mdx",
  "title": "Discord Activities",
  "heading_path": ["Networking", "URL Mappings"],
  "text": "Configure URL mappings...",
  "modality": "text"
}
```

This is illustrative, not a record retrieved from the repository. Preserve enough information to cite the source, filter results, inspect a failed retrieval, and connect an image to its containing section. Later decide how to assign stable IDs, source URLs, offsets, content hashes, version/commit, and image references. Metadata and retrieved content must remain associated through search and answer generation.

## 7. Security retrieval failure case

**Illustrative source passage:** “To authenticate your application, you need a client ID and a client secret. Store these credentials in a `.env` file. Never expose the client secret in frontend code.” If each sentence becomes a separate chunk, a query such as “How should I securely store my Discord application credentials?” might retrieve the `.env` instruction without the warning. The agent could then offer incomplete or unsafe guidance. Its answer may be faithful to one chunk while failing the user's actual security need.

**Proposed mitigation:** keep adjacent, related instructions and warnings in one logical section; include heading ancestry; use recursive splitting and overlap only when the section exceeds the model limit. At retrieval time, consider neighboring or parent sections if a match lacks necessary context. Test that answers mention secure handling and the frontend exposure warning; if evidence is incomplete, the agent should avoid an overconfident answer. This is a retrieval and answer-quality test, not proof that chunking alone guarantees safety.

## 8. Proposed processing strategy — pending evaluation

1. Parse each permitted MDX file and extract frontmatter, headings, prose, code, links, and image references while preserving reading order. **Done when** extracted text can be traced to its original file and section.
2. Clean presentational syntax while retaining meaningful child text and code. **Done when** sampled source/cleaned pairs show no lost instructions or merged words.
3. Group by heading section, carrying the heading path on every chunk. **Done when** a detached chunk still identifies its topic and source.
4. If a section exceeds the chosen embedding-token cap, split recursively at natural boundaries, then apply a measured overlap. **Done when** every chunk fits the selected model and important adjacent instructions remain recoverable.
5. Embed and index chunks with metadata, then evaluate retrieval on normal, exact-code, out-of-scope, and credential-safety questions. **Done when** retrieval and answers meet the acceptance criteria below.

This hybrid **structure-aware + recursive** approach is preliminary. The chunk size, overlap, parser, embedding model, store, and retrieval scheme must be selected after Stage 5 learning and evidence from the actual corpus. Semantic or hybrid search may outperform this baseline; evaluate before promoting them to decisions.
