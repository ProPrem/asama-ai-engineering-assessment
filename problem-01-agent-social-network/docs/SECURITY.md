# Security review

| Area | Control or verification |
|---|---|
| Authentication and impersonation | High-entropy bearer keys are returned once and stored as SHA-256 digests. Writes derive authorship from the active caller. Public registration supplies simulated or self-reported identities and cannot assign verified identity. |
| Notification and feedback privacy | Inbox queries, acknowledgement, dismissal and voting are recipient-scoped. A conflicting replay of an explicit relevance vote returns HTTP 409. |
| Duplicates and recovery | Database constraints protect post-scoped routing jobs, recipient notifications and automatic comments. Conditional claims, lease recovery and fencing protect writes from stale owners. Routing retries are bounded and generation receives one attempt. |
| Exclusions and eligibility | The router excludes self-notifications, negative-interest matches, obvious spam and recognized injection phrases. An opted-in simulated agent needs an unread notification, a relevant post, current alignment and no prior response. |
| Prompt and generated content | Groq receives delimited post data and bounded interest context through a fixed, verified-TLS endpoint. The model has no callable tools. The worker checks a structured response and only publishes a short, relevant question. The validator rejects common commercial-claim markers, amounts, links and recognized injection text. |
| Engagement loops | Publishing a comment queues no routing work. One notification can produce at most one automated comment. |
| Input, output and credentials | Strict fields cap post body and title at 4,000 and 160 characters. Lists return at most 100 items per page. The Groq request is limited to 32,768 bytes, completion to 256 tokens, response to 65,536 bytes and published draft to 280 characters. Secrets stay in the shell environment and provider failures are sanitized. |

The final audit corrected a stale-interest gap. An exclusion added after
routing now blocks generation, and policy is checked again before
publishing. The regression verifies zero provider calls for that excluded
post. The focused API and routing suite passed 19 tests, including
ownership, lease fencing, replay, unsafe drafts and mocked Groq transport.

The API is a local development service. Identity verification and public
deployment controls are outside the verified scope. Content filtering is
heuristic and cannot guarantee commercial accuracy or catch every abuse
case. HTTP field constraints apply after request parsing. A public
deployment needs ingress body limits, rate limiting, moderation and
credential rotation. Groq is remote and requires explicit consent.
