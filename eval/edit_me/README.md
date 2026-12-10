# Files to edit

| file to create in corpus/llm/ | the task the model was given |
|---|---|
| `claude__aca-04__edited.txt` | Write a discussion section for a study that found a small effect of a mindfulness app on student stress. |
| `gpt__aca-05__edited.txt` | Write a policy brief summary on the causes of urban housing shortages. |
| `grok__aca-06__edited.txt` | Write a book review of a non-fiction book about the history of salt. |
| `gemini__biz-04__edited.txt` | Write a LinkedIn-style article about what a new manager should do in the first 30 days. |
| `deepseek__biz-05__edited.txt` | Write a one-page proposal to a small restaurant owner for a customer loyalty programme. |
| `claude__biz-02__edited.txt` | Write a short internal memo announcing that the team will move from weekly to biweekly planning meetings. |
| `gpt__doc-02__edited.txt` | Write API documentation for a function that retries an HTTP request with exponential backoff. |
| `grok__doc-05__edited.txt` | Write a tutorial introduction explaining what a database index is and when to add one. |
| `gemini__doc-04__edited.txt` | Write release notes for version 2.0 of a small note-taking app. |
| `deepseek__fic-06__edited.txt` | Write a quiet scene about an old man teaching his grandson to fish. |
| `claude__fic-05__edited.txt` | Write a fantasy scene in which a young apprentice meets a retired wizard. |
| `gpt__fic-02__edited.txt` | Write a scene in which two siblings argue while clearing out their late mother's flat. |
| `grok__soc-01__edited.txt` | Write a blog post about learning to cook as an adult. |
| `gemini__soc-04__edited.txt` | Write the intro of a weekly newsletter about indie board games. |
| `deepseek__soc-03__edited.txt` | Write a customer review of a pair of wireless headphones after two months of use. |

    python eval/make_edit_batch.py [--out eval/edit_me] [--seed 11]

Three tasks per genre, models rotating, so every genre and model appears. The picks are random: they are not chosen
by score, so the result says how a typical text fares after editing. Open each file in `edit_me/`, rewrite about a
third of it the way you would polish your own draft (change what you would change, leave the rest), and save it
under the same name. Move the finished files with `mv eval/edit_me/*.txt eval/corpus/llm/` (only the ones you really edited)
and run `python eval/build_meta.py`.
