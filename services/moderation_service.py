# Community post validation and rate-limit rules.
# Changes here can affect what students may post and how often they can post.

import re
from datetime import datetime, timedelta, timezone

from models import CommunityPost


# CONTROLS: Stores the blocked message value for this module.
BLOCKED_MESSAGE = (
    "Post blocked: please keep discussions respectful, academic, and free of "
    "restricted words or spam links"
)
# CONTROLS: Stores the post rate limit message value for this module.
POST_RATE_LIMIT_MESSAGE = "Please wait 15 seconds between posts."
# CONTROLS: Stores the maximum request body size for this module.
MAX_CONTENT_LENGTH = 280
# CONTROLS: Stores the post interval value for this module.
POST_INTERVAL = timedelta(seconds=15)

# CONTROLS: Stores the restricted terms value for this module.
_RESTRICTED_TERMS = (
    "arse", "asshole", "bastard", "bitch", "blowjob", "cock", "crap",
    "cunt", "damn", "dick", "dildo", "erection", "faggot", "fuck", "heil",
    "hentai", "idiot", "kike", "loser", "masturbation", "moron",
    "motherfucker", "naked", "nigger", "nipple", "nsfw", "nude", "orgasm",
    "penis", "porn", "pornography", "piss", "rape", "retard", "sex", "shit",
    "slut", "spic", "stupid", "tranny", "vagina", "wetback", "whore", "xxx",
)
# CONTROLS: Stores the harassment phrases value for this module.
_HARASSMENT_PHRASES = (
    "gas them", "go die", "kill all", "kill yourself", "i will find you",
    "i will hurt you", "you are worthless", "white power",
)
# CONTROLS: Stores the url pattern value for this module.
_URL_PATTERN = re.compile(
    r"(?:https?://|www\.)|"
    r"\b(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,}\b",
    re.IGNORECASE,
)
# CONTROLS: Stores the phone pattern value for this module.
_PHONE_PATTERN = re.compile(r"(?<!\w)\+?[\d][\d\s().-]{8,}[\d](?!\w)")
# CONTROLS: Stores the repeated character pattern value for this module.
_REPEATED_CHARACTER_PATTERN = re.compile(r"(.)\1{5,}", re.IGNORECASE)


# CONTROLS: Checks whether post text contains a restricted term.
def _contains_restricted_term(text):
    for term in _RESTRICTED_TERMS:
        # CONTROLS: Stores the term pattern value for the contains restricted term workflow.
        term_pattern = r"\W*".join(re.escape(character) for character in term)
        if re.search(rf"(?<![a-z]){term_pattern}(?![a-z])", text):
            return True
    return False


# CONTROLS: Checks post text for length, restricted content, and rate limits.
def validate_community_content(content, user_id=None, check_post_rate=False):
    """Return a rejection message or None for content allowed in the feed."""
    if not isinstance(content, str):
        return BLOCKED_MESSAGE

    # CONTROLS: Stores the text value for the validate community content workflow.
    text = content.strip()
    if not text or len(text) > MAX_CONTENT_LENGTH:
        return BLOCKED_MESSAGE

    # CONTROLS: Stores the normalized value for the validate community content workflow.
    normalized = re.sub(r"\s+", " ", text.casefold())
    # CONTROLS: Stores the substitutions value for the validate community content workflow.
    substitutions = str.maketrans(
        {"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s"}
    )
    # CONTROLS: Stores the normalized value for the validate community content workflow.
    normalized = normalized.translate(substitutions)
    if (
        _URL_PATTERN.search(text)
        or _REPEATED_CHARACTER_PATTERN.search(text)
        or _contains_restricted_term(normalized)
        or any(phrase in normalized for phrase in _HARASSMENT_PHRASES)
    ):
        return BLOCKED_MESSAGE

    for candidate in _PHONE_PATTERN.findall(text):
        if sum(character.isdigit() for character in candidate) >= 10:
            return BLOCKED_MESSAGE

    if check_post_rate and user_id is not None:
        # CONTROLS: Stores the latest post value for the validate community content workflow.
        latest_post = (
            CommunityPost.query.filter_by(user_id=user_id)
            .order_by(CommunityPost.created_at.desc())
            .first()
        )
        if latest_post:
            # CONTROLS: Stores the created at value for the validate community content workflow.
            created_at = latest_post.created_at
            if created_at.tzinfo is not None:
                # CONTROLS: Stores the created at value for the validate community content workflow.
                created_at = created_at.astimezone(timezone.utc).replace(tzinfo=None)
            # CONTROLS: Stores the now value for the validate community content workflow.
            now = datetime.now(timezone.utc).replace(tzinfo=None)
            if now - created_at < POST_INTERVAL:
                return POST_RATE_LIMIT_MESSAGE

    return None
