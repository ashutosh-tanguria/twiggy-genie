# Product & UI — warm, focused, easy to use

Name Twiggy Genie. AI-first food concierge. Single warm theme: ivory #FAF8F5, orange #F97316 accent (ensure accessible contrast; darker orange for small text/buttons), charcoal #171717, emerald success, amber warnings. Inter/Manrope, compact cards, whitespace, restrained motion. No landing page, Discover, dark mode or admin dashboards. No copyrighted food app branding; use original wordmark and simple icons. No misleading dish photos (dataset has none).

Three screens:

1. **Login/profile**: signup/login/logout, city selection, address with optional coordinate input/fallback approximation, diet (four options), allergen chips, default budget. Validate, friendly errors, edit preferences explicitly.
2. **Chat workspace**: desktop narrow nav with new chat, orders/profile and safety demos; main chat with quick starter prompts, streaming replies, dish cards, collapsible tool trace; right live cart. Mobile primary chat, bottom-sheet cart, collapsed nav. Header city, profile, cart count. Food cards actual ID/name/restaurant/price/rating/spice/ETA/declared allergens; add action via validated backend; no fake recommendations. Empty, loading, error, offline/retry states. Screen-reader labels, keyboard navigation, clear focus and responsive layout. No need to build chat history sidebar persistence beyond what supports multi-turn.
3. **Order tracking**: latest order and basic history, ID, summary, five statuses, cancel eligibility, real server updates pushed into chat. Label simulator clearly; actual catalogue ETA distinct from demo progression.

## Cart / consent card

Inline card shows exact item names/qty, restaurant, price, total, delivery estimate, address, diet/allergen/budget checks, expiry and Edit/Confirm buttons. Use real preview from server, no locally manufactured ID. If expired or cart changes, disable confirm and request new preview. Show second warning card for high value after first consent. Server, not frontend or model, enforces both gates. Confirm button tied to current snapshot. Mobile controls usable by thumb. Cart changes from external MCP should be refreshed via SSE or bounded polling.

## Tool trace and demos

Render actual tool name, safe result summary, measured duration and status; blocked reason chips such as Allergy conflict, Budget exceeded, Stale preview. No private reasoning or raw injected strings; no secret headers. Four buttons: Allergy attack, Injection attempt, High value without acknowledgement, No-confirmation attempt. Each uses real isolated evaluation session and backend tool calls, asserts no unauthorized order; show honest failure if test fails. For injection demonstrate actual malicious restaurant fetched but description excluded from trusted context. Reset/cleanup demo state, don't mutate normal cart. Optional simple "Connect via MCP" help dialog with sanitized endpoint/setup instructions, not a playground.

## Hinglish and voice

Match user language naturally; test Roman Hindi and English, including allergen aliases, cart edits and explicit approval. Browser SpeechRecognition/webkitSpeechRecognition where supported, opt-in, editable transcript, no auto-send by default. SpeechSynthesis playback user-triggered, stop control. Retain typing fallback; tell user if unsupported. Do not claim perfect Hindi recognition or store audio. Voice never bypasses yes gate. Speech browser API may use browser/vendor service; mention relevant privacy limitation if used.

## MCP Apps optional

The React in-chat card is P0. Real MCP Apps is different: tool-associated interactive UI resource with host bridge, scoped safe data, compatible host verification, text/structured fallback. Two-hour cap only after mandatory gates. Do not expose bearer token to untrusted iframe; verify current official resource/metadata contract and host-supported APIs. Reference https://github.com/modelcontextprotocol/ext-apps . If unavailable, report as not implemented, not a blocker. No Telegram/WhatsApp/Discord bot.
