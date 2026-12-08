# Login-code automatic send — hook worker instruction
#
# CHANGED 2026-12-09 00:50 Tehran (user's instruction: the main agent
# takes this part over, always). The old design (worker reads Gmail
# in its own browser) FAILED 3 times (requests 2, 3, 4): a background
# worker has no Gmail session and cannot use the saved login or pass
# Google's phone approval, so it could never read the code. The live
# test on 2026-12-09 00:46 succeeded only when the MAIN AGENT did the
# steps by hand (Gmail browser task + send_bot_message.py + panel
# entry). New design: the hook worker ONLY hands the request to the
# main agent; the main agent reads the code and delivers it, every
# time. The old worker steps below are kept for reference only and
# must NOT be executed by the hook worker anymore.
#
# SECURITY — read first, no exceptions:
# - The login code digits live ONLY in your working memory and in the
#   single `--text` argument of ONE `tools/send_bot_message.py` call.
#   NEVER write the digits to any file, the DB, a log, a report, a
#   chat message other than the delivery itself, or your final summary.
#   NEVER include the digits (or part of them) in any output.
# - Single-use: the atomic DB claim (step 1) decides the one winner.
#   On UNKNOWN send outcome, NEVER retry with the same code — resolve
#   the request as `failed` and tell both parties to request a fresh
#   code.
# - The request expires 10 minutes after it was registered
#   (`expires_at` in the payload). Never deliver to an expired request.
#
# Steps (work dir: ~/workspace/sangstonebot):
#
# 1. CLAIM the request (single-winner lock). Run, with the request id
#    from the wake payload:
#      python3 -c "import asyncio; from db import claim_login_code_request; \
#        print(asyncio.run(claim_login_code_request('data/sangstone.db', <id>)))"
#    If it prints False, another run won or the request expired/changed:
#    STOP silently — do not read Gmail, do not send anything.
#
# 2. READ the code in the LIVE BROWSER (only route — the Gmail API
#    connector redacts code digits to a [credential] placeholder in
#    every output path, so the connector/CLI can NEVER see them):
#    - Open https://mail.google.com in a browser task. It must be
#      signed in as ekhtesasiyek@gmail.com. If it lands on a Google
#      sign-in or a security challenge, STOP: you cannot sign in
#      yourself — go to step 4 (failure) and say sign-in is needed.
#    - Search: from:info@digikala.com subject:اعتبارسنجی — open the
#      NEWEST message. The code digits follow the line
#      «لطفا از این کد برای اعتبارسنجی ایمیل خود استفاده نمایید:».
#      Read the digits visually from the page. Note only "visible,
#      N digits" for yourself — never write the digits down.
#    - If no new code email is there, or the digits are not visible,
#      go to step 4 (failure).
#
# 3. SEND once to the requester (platform + chat id from the payload):
#      python3 tools/send_bot_message.py --platform <telegram|bale> \
#        --telegram-id <id> / --bale-id <id> \
#        --text "🔐 کد ورود دیجی‌کالا
#
#        <code>
#
#        فقط یک بار قابل استفاده است؛ بعد از استفاده این پیام را پاک کن.
#        زمان: <Shamsi now, e.g. ۱۷ آذر ۱۴۰۵، ساعت ...>"
#    (Use --text, NOT --text-file, so nothing is written to disk.)
#    If the send reports success, resolve the request as delivered and
#    write the code-free receipt:
#      python3 -c "import asyncio; from db import resolve_login_code_request, log_login_code_delivery; \
#        asyncio.run(resolve_login_code_request('data/sangstone.db', <id>, 'delivered')); \
#        asyncio.run(log_login_code_delivery('data/sangstone.db', 'req-<id>'))"
#    Then report ONLY: delivered, to whom (platform/chat), and how long
#    the request-to-delivery took. Never the code.
#
# 4. FAILURE (any step: claim lost, browser not signed in, no email,
#    digits not visible, send provably failed): resolve the request as
#    `failed` (same one-liner as step 3 with 'failed' and no receipt),
#    then notify BOTH the requester (same send tool, code-free text)
#    and the owner chats (Telegram 2031059511, Bale 2128791021) in
#    Persian: automatic delivery failed, no code was sent or stored,
#    the owner should send the code manually via /logincode → «📤 ارسال
#    کد» (the v1.2.3 manual flow). If the send outcome is UNKNOWN,
#    resolve as `failed` and say a fresh code must be requested.
#
# 5. FALLBACK RECIPIENTS (only when NO pending requester can be
#    identified — not the normal path): the code goes to the owner
#    chats (Telegram 2031059511, Bale 2128791021) and Heydar on Bale
#    (1549620209). Verify the set from the users table at runtime;
#    Heydar has NO Telegram row, so no Telegram copy to him exists
#    until he starts the Telegram bot — never claim it was sent there.
#    Never send to strangers or to anyone outside this set.
#
# 6. VM REPLACEMENT: if a `delivering` row is older than its
#    `expires_at`, it is dead — resolve it `failed`, notify, do not
#    retry. If delivery already happened but resolve did not, check
#    the delivery receipt (`log_login_code_delivery`) before sending
#    again — never double-send.
