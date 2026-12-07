# tikrehev content engine (not published)

Branch for long-tail article drafting. The live site is on `main`.

On the Mac (Ollama + gemma3:12b running):

    git pull
    python3 scripts/draft_articles.py

Drafts land in `articles/drafts/`. Commit and push them; Claude fact-checks, polishes,
and publishes them to `main` with build_site.py --articles.
