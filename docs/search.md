# How search works

## The access rule comes first

Most search tools find matches and then remove what the reader can't see. That leaks. Scores depend on how common a word is, so hidden documents still change the order of what is shown.

LibraryCard starts from the list of passages the card may read, worked out in SQL. Word counts, averages and scores are built from that list alone.

A test proves it: it saves a card's results for six questions, adds 30 hidden documents full of the same words, and checks that the results are identical, scores and order included. See `test_a_hidden_document_changes_nothing_a_card_can_see` in [`test_search.py`](../tests/test_search.py).

This is also why SQLite's built-in text search isn't used. Its ranking counts words across every document.

## Finding passages

1. Documents are cut into passages of about 700 characters at paragraph ends. The exact start and end are kept.
2. Common words are dropped, and endings are trimmed so that "invoices" finds "invoice".
3. Passages are scored with [BM25](https://en.wikipedia.org/wiki/Okapi_BM25), a standard formula that favors rare words and short passages.
4. If the best passage holds less than half of the question's word weight, the answer is "Nothing here answers that reliably."

## Search by meaning

If LM Studio or Ollama has an embedding model, it can be turned on in the Library page. Each allowed passage is compared exactly, and the two lists are merged by rank. Vectors from different models are never compared.

The closeness limit of 0.72 was set for `nomic-embed-text-v1.5`. Other models score differently and may answer too often or too rarely.

## The test

There are 40 questions about 26 made-up documents. The card reads Handbook and Projects. It can't read Finance and Personal.

| Kind | Questions | Right result |
|---|---|---|
| Has an answer | 25 | The right words in the top five passages |
| No answer anywhere | 8 | Nothing |
| Answer is off limits | 7 | Nothing |

I set the limits on 27 questions and kept 13 aside. The full output is in [`search-results.json`](search-results.json).

| Method | Answered, first 27 | Answered, kept aside | Refused correctly, all 40 | Hidden shown |
|---|---|---|---|---|
| Words | 18 of 18 | 6 of 7 | 14 of 15 | 0 |
| Meaning only | 16 of 18 | 5 of 7 | 15 of 15 | 0 |
| Words and meaning | 18 of 18 | 6 of 7 | 14 of 15 | 0 |

**What it missed**

- "Who repairs the van when fuel is low?" is a badly worded question of mine. I left it in, because people ask badly worded questions.
- "What is the wifi password for the office?" should find nothing. The handbook page about passwords matched instead.
- Meaning alone also missed three clear questions, which is why it adds to word search and doesn't replace it.

Run the test yourself:

```sh
uv run librarycard measure
uv run librarycard measure --place lmstudio --model text-embedding-nomic-embed-text-v1.5
```

## Limits

I wrote both the documents and the questions, and the library is small. The test shows that the rules work. It doesn't predict results on your files.
