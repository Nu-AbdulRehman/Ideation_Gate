# 0015: Gemini as an optional hosted provider behind M5

**Status:** DECIDED (Member 1, 2026-12-06). Groq stays the default. Gemini is switched on in config to try it. Member 2 confirms by approving the PR that adds this record.

## Context

Decision 0013 keeps Groq on its free tier: 8k tokens a minute per model. The first live runs (`resources.md` measurement 6, issue #75) show that limit breaking whole workflows:
- a Validate on the scorer fallback needs about 11k tokens in one burst;
- a Discover reaches about 11k tokens by its critic step and then fails on Groq's 429.

Member 1 read this project's free-tier limits for `gemini-3.5-flash-lite` in AI Studio: 15 requests a minute, 250,000 tokens a minute and 500 requests a day. They asked for Gemini as an option.

## Options

1. **Keep Groq only, and fix the 429 handling (#75).** Still needed, but it only waits out the limit; a Discover still crawls at 8k a minute.
2. **Replace Groq with Gemini.** Rejected: it would change the model behind every hosted call at once, and nothing has been measured on Gemini yet.
3. **Add Gemini as a second provider behind the same M5 route, chosen by `hosted_provider` in `config/models.yaml`.** Chosen.

## Decision

- **Switch:** M5 `POST /llm` reads `hosted_provider` (`groq` by default, or `gemini`) and calls that provider's OpenAI-compatible `chat/completions` with that provider's key (`GROQ_API_KEY` or `GEMINI_API_KEY` in the `llm-keys` Secret).
- **Model mapping:** callers don't change. They still ask for the model ids in `roles`, and the provider's `model_map` translates them (`openai/gpt-oss-120b` and `openai/gpt-oss-20b` both become `gemini-3.5-flash-lite`, the stable free-tier Flash-Lite on Google's models page, 2026-12-06).
- **Rules that still hold:** budgets, the rate bucket, bounded retries and traces work as before. M5 is still the only exit to a model (CLAUDE.md §1.7), and the scorer stays local-first with the hosted model as fallback only (§1.9).

## Why

All the switching sits in one config value and one module. Groq remains the default and the fallback-to-default if the Gemini key is missing (503, never a crash). The comparison can be made with the same harness and labelled set (§1.12).

## Cost

- **Privacy:** on the free tier, Google may use prompts and responses to improve its products. Idea text and profiles would leave the cluster under those terms. Read the Gemini API terms before using it with real users; the demo uses test accounts.
- **Unverified on this endpoint, to check live with the first key:**
  - Checked live on k3d (2026-12-06): the `json_schema` response format the validators send (#66) and the `usage` token fields both work through Gemini's OpenAI-compatible endpoint.
- **15 requests a minute is the tight limit, not tokens.** A slot opens every 4 s, so M5 lets a call queue for up to `max_rate_wait_seconds` (15 s for Gemini, under the critic's 30 s timeout) before answering 429. Groq keeps its 2 s. A Discover is slower but stays inside the limit. 500 requests a day is about 10 to 20 full runs.
- **Thinking can't be turned off on Gemini 3 models.** `reasoning_effort: low` keeps it short, but each call carries thinking tokens.
- **A switch changes every hosted answer.** Re-run the evaluation harness after switching, and record both results (§1.12, G§10).
- **Prices are 0 on the free tier,** so the cost budget doesn't bite there. The token and call budgets still do.

## AI use

Claude Code wrote the provider switch, the tests and this record at Member 1's request. It read Google's OpenAI-compatibility, models and rate-limit pages and marked what they don't confirm. Member 1 chose to add Gemini as an option and supplied the rate limits from AI Studio.
