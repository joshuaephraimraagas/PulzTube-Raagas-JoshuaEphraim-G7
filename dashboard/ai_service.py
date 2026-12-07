import json
import os
import re
import urllib.error
import urllib.request

from PIL import Image, ImageStat

GROQ_CHAT_URL = "https://api.groq.com/openai/v1/chat/completions"
DEFAULT_GROQ_MODEL = "openai/gpt-oss-120b"

def _extract_json_object(raw_text):
    text = (raw_text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        return json.loads(text[start : end + 1])
    return json.loads(text)

def call_groq_json(system_prompt, user_prompt, api_key=None, model=None, urlopen=urllib.request.urlopen):
    key = (api_key if api_key is not None else os.environ.get("GROQ_API_KEY", "")).strip()
    if not key:
        return None, "GROQ_API_KEY is not configured in .env; using built-in rule-based fallback."

    selected_model = (model or os.environ.get("GROQ_MODEL", "")).strip() or DEFAULT_GROQ_MODEL

    body = json.dumps({
        "model": selected_model,
        "temperature": 0.4,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }).encode("utf-8")

    request = urllib.request.Request(
        GROQ_CHAT_URL,
        data=body,
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            "User-Agent": "PulzTube/1.0",
        },
        method="POST",
    )

    try:
        with urlopen(request, timeout=20) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 429:
            return None, "Groq API rate limit reached (HTTP 429); using built-in rule-based fallback."
        try:
            err_body = json.loads(exc.read().decode("utf-8"))
            detail = err_body.get("error", {}).get("message", f"HTTP {exc.code}")
        except Exception:
            detail = f"HTTP {exc.code}"
        return None, f"Groq API error ({detail}); using built-in rule-based fallback."
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        return None, f"Groq API unavailable ({exc}); using built-in rule-based fallback."

    try:
        content = payload["choices"][0]["message"]["content"]
        parsed = _extract_json_object(content)
        if not isinstance(parsed, dict):
            return None, "Unexpected AI response format; using built-in rule-based fallback."
        return parsed, None
    except (KeyError, IndexError, TypeError, json.JSONDecodeError):
        return None, "Could not parse AI response; using built-in rule-based fallback."

def _clamp_score(value, default=75):
    try:
        return max(0, min(100, int(round(float(value)))))
    except (TypeError, ValueError):
        return default

def analyze_thumbnail_image(uploaded_file):
    if not uploaded_file:
        return {}
    try:
        if hasattr(uploaded_file, "seek"):
            uploaded_file.seek(0)
        with Image.open(uploaded_file) as img:
            width, height = img.size
            rgb = img.convert("RGB")
            gray = rgb.convert("L")
            gray_stat = ImageStat.Stat(gray)
            hsv = rgb.convert("HSV")
            hsv_stat = ImageStat.Stat(hsv)

            brightness = round(gray_stat.mean[0], 1)
            contrast = round(gray_stat.stddev[0], 1)
            saturation = round(hsv_stat.mean[1], 1)
            aspect_ratio = round(width / height, 2) if height else 0
            is_hd = width >= 1280 and height >= 720
            is_16_9 = abs(aspect_ratio - 1.78) <= 0.12

        if hasattr(uploaded_file, "seek"):
            uploaded_file.seek(0)

        return {
            "width": width,
            "height": height,
            "aspect_ratio": aspect_ratio,
            "is_hd": is_hd,
            "is_16_9": is_16_9,
            "brightness": brightness,
            "contrast": contrast,
            "saturation": saturation,
        }
    except Exception:
        if hasattr(uploaded_file, "seek"):
            try:
                uploaded_file.seek(0)
            except Exception:
                pass
        return {}

def evaluate_niche(niche, target_audience="", upload_frequency="", channel_goal="", **api_kwargs):
    system_prompt = (
        "You are PulzTube, an encouraging YouTube strategy coach for beginner creators. "
        "Return ONLY valid JSON with keys: "
        "score (int 0-100), summary (string), competition_level (Low/Medium/High), "
        "audience_potential (Low/Medium/High), consistency_requirement (string), "
        "strengths (list of 3 strings), challenges (list of 3 strings), "
        "opportunities (list of 3 strings), action_steps (list of 3 strings)."
    )
    user_prompt = (
        f"Evaluate this YouTube niche for a beginner creator:\n"
        f"- Niche: {niche}\n"
        f"- Target Audience: {target_audience or 'General beginners'}\n"
        f"- Planned Upload Frequency: {upload_frequency or '1 video per week'}\n"
        f"- Goal: {channel_goal or 'Steady channel growth'}"
    )
    data, err = call_groq_json(system_prompt, user_prompt, **api_kwargs)
    if data:
        return {
            "score": _clamp_score(data.get("score"), 78),
            "summary": str(data.get("summary", "")),
            "competition_level": str(data.get("competition_level", "Medium")),
            "audience_potential": str(data.get("audience_potential", "High")),
            "consistency_requirement": str(data.get("consistency_requirement", "1-2 uploads per week")),
            "strengths": list(data.get("strengths", []))[:5],
            "challenges": list(data.get("challenges", []))[:5],
            "opportunities": list(data.get("opportunities", []))[:5],
            "action_steps": list(data.get("action_steps", []))[:5],
        }, False, None

    lower = niche.lower()
    word_count = len(niche.split())
    broad_niches = {"gaming", "vlog", "vlogs", "music", "comedy", "lifestyle", "tech", "fitness"}
    if lower.strip() in broad_niches or word_count == 1:
        competition = "High"
        score = 68
        opportunity_tip = f"Narrow '{niche}' into a specific sub-niche (e.g., beginner guides or budget gear for {niche})."
    elif word_count >= 3:
        competition = "Low to Medium"
        score = 84
        opportunity_tip = f"Your focused sub-niche ('{niche}') makes it easier to rank in YouTube search quickly."
    else:
        competition = "Medium"
        score = 78
        opportunity_tip = f"Pair '{niche}' with a clear viewer outcome (tutorials, teardowns, or beginner mistakes)."

    fallback = {
        "score": score,
        "summary": (
            f"'{niche}' has solid audience demand for beginner creators when positioned around clear, "
            f"searchable viewer problems and a repeatable series format."
        ),
        "competition_level": competition,
        "audience_potential": "High" if score >= 75 else "Medium",
        "consistency_requirement": upload_frequency or "1 long-form video + 2 Shorts per week",
        "strengths": [
            f"Clear thematic identity around {niche} helps YouTube recommend your videos to the right viewers.",
            f"Strong potential for evergreen search-driven tutorials targeting {target_audience or 'beginners'}.",
            "Easy to batch-plan repeatable formats (step-by-step guides, checklists, and myth-busters).",
        ],
        "challenges": [
            f"{competition} competition from established creators means strong titles and thumbnails are essential.",
            "Early videos need clear hooks in the first 15 seconds to retain new viewers.",
            "Consistency over the first 15-20 uploads is critical before algorithmic momentum builds.",
        ],
        "opportunities": [
            opportunity_tip,
            f"Create a 5-part 'Beginner's Roadmap to {niche}' playlist to increase session watch time.",
            f"Answer the top 10 questions {target_audience or 'newcomers'} search for in {niche}.",
        ],
        "action_steps": [
            f"Define 3 core content pillars inside {niche} so viewers know why to subscribe.",
            "Plan your next 4 videos in the Content Planner before filming to stay consistent.",
            "Use the Title and Keyword tools before publishing each upload.",
        ],
    }
    return fallback, True, err

def evaluate_content(title, description="", niche="", thumbnail_concept="", keywords="", **api_kwargs):
    system_prompt = (
        "You are PulzTube, a YouTube content evaluation coach for beginners. "
        "Return ONLY valid JSON with keys: "
        "score (int 0-100), summary (string), title_feedback (string), "
        "description_feedback (string), thumbnail_feedback (string), keyword_feedback (string), "
        "strengths (list of 3 strings), improvements (list of 4 concrete step-by-step strings)."
    )
    user_prompt = (
        f"Evaluate this planned/existing YouTube video:\n"
        f"- Niche: {niche or 'General'}\n"
        f"- Title: {title}\n"
        f"- Description/Outline: {description or 'Not provided'}\n"
        f"- Thumbnail Concept: {thumbnail_concept or 'Not provided'}\n"
        f"- Keywords/Tags: {keywords or 'Not provided'}"
    )
    data, err = call_groq_json(system_prompt, user_prompt, **api_kwargs)
    if data:
        return {
            "score": _clamp_score(data.get("score"), 76),
            "summary": str(data.get("summary", "")),
            "title_feedback": str(data.get("title_feedback", "")),
            "description_feedback": str(data.get("description_feedback", "")),
            "thumbnail_feedback": str(data.get("thumbnail_feedback", "")),
            "keyword_feedback": str(data.get("keyword_feedback", "")),
            "strengths": list(data.get("strengths", []))[:5],
            "improvements": list(data.get("improvements", []))[:6],
        }, False, None

    score = 60
    strengths = []
    improvements = []
    title_len = len(title.strip())
    if 30 <= title_len <= 65:
        score += 12
        strengths.append("Title length sits in the ideal 30-65 character YouTube display range.")
    else:
        improvements.append("Aim for a title between 35 and 60 characters so it never gets cut off on mobile.")

    if description and len(description.strip()) >= 80:
        score += 10
        strengths.append("Description provides helpful context for viewers and YouTube search indexing.")
    else:
        improvements.append("Expand your description to 120+ words with a strong first 2 lines and chapter timestamps.")

    if thumbnail_concept and len(thumbnail_concept.strip()) >= 15:
        score += 9
        strengths.append("You have a planned thumbnail concept aligned with the video topic.")
    else:
        improvements.append("Define a clear thumbnail focal point with 2-4 bold words that complement (not repeat) the title.")

    if keywords and len([k for k in keywords.split(",") if k.strip()]) >= 3:
        score += 9
        strengths.append("Keywords are present to help guide searchability.")
    else:
        improvements.append("Add 5-8 specific long-tail keywords in your description and tags.")

    if not strengths:
        strengths.append("You have a clear starting topic ready to refine into a viewer-focused video.")
    improvements.append("Open the first 15 seconds by confirming the title's promise immediately without a long intro.")

    fallback = {
        "score": _clamp_score(score),
        "summary": f"Your video concept '{title}' is well-positioned once title, description, thumbnail, and keywords work together.",
        "title_feedback": f"Current title is {title_len} characters. Keep the main benefit or curiosity hook in the first 40 characters.",
        "description_feedback": (
            "Good foundation — include your primary keyword naturally in the first 2 sentences and add a clear CTA."
            if description else "Add a 2-sentence hook summary, key takeaways, and timestamps."
        ),
        "thumbnail_feedback": (
            "Ensure high contrast between subject and background, with large readable text."
            if thumbnail_concept else "Plan a single focal subject + 2-4 words of high-contrast text."
        ),
        "keyword_feedback": (
            "Align your top 3 keywords across the title, first paragraph of the description, and tags."
            if keywords else "Use the Keyword & Tag Recommendations tool to pick 5-8 searchable terms."
        ),
        "strengths": strengths,
        "improvements": improvements,
    }
    return fallback, True, err

def evaluate_title(title, niche="", target_audience="", **api_kwargs):
    system_prompt = (
        "You are PulzTube, a YouTube title optimization specialist for beginner creators. "
        "Return ONLY valid JSON with keys: "
        "score (int 0-100), summary (string), clarity_score (int 0-100), engagement_score (int 0-100), "
        "strengths (list of 3 strings), improvements (list of 3 strings), "
        "suggested_titles (list of 5 improved YouTube title strings)."
    )
    user_prompt = (
        f"Evaluate and improve this YouTube video title:\n"
        f"- Proposed Title: {title}\n"
        f"- Niche: {niche or 'General'}\n"
        f"- Target Audience: {target_audience or 'Beginners'}"
    )
    data, err = call_groq_json(system_prompt, user_prompt, **api_kwargs)
    if data:
        return {
            "score": _clamp_score(data.get("score"), 75),
            "clarity_score": _clamp_score(data.get("clarity_score"), 78),
            "engagement_score": _clamp_score(data.get("engagement_score"), 72),
            "summary": str(data.get("summary", "")),
            "strengths": list(data.get("strengths", []))[:5],
            "improvements": list(data.get("improvements", []))[:5],
            "suggested_titles": list(data.get("suggested_titles", []))[:5],
        }, False, None

    clean_title = title.strip()
    length = len(clean_title)
    has_number = bool(re.search(r"\d+", clean_title))
    power_words = {"how", "best", "mistakes", "guide", "tips", "why", "secret", "fast", "beginner", "easy", "stop", "truth"}
    has_power = any(w in clean_title.lower().split() for w in power_words)

    clarity = 80 if 25 <= length <= 65 else 64
    engagement = 68 + (12 if has_number else 0) + (10 if has_power else 0)
    overall = int(round((clarity + engagement) / 2))

    strengths = []
    improvements = []
    if 25 <= length <= 65:
        strengths.append(f"Good length ({length} characters) — readable on desktop and mobile.")
    else:
        improvements.append(f"Title is {length} characters; aim for 40-60 characters to avoid truncation.")
    if has_number:
        strengths.append("Includes a specific number, which improves scannability and click-through rate.")
    else:
        improvements.append("Consider adding a concrete number or timeframe (e.g., '5 Steps', 'In 10 Minutes').")
    if has_power:
        strengths.append("Uses an engaging hook word that signals clear viewer value.")
    else:
        improvements.append("Add a stronger value or curiosity trigger (e.g., 'Mistakes to Avoid', 'Step-by-Step').")
    if not strengths:
        strengths.append("Clearly introduces the core subject of your video.")

    base_topic = clean_title.rstrip(".!?")
    niche_suffix = f" ({niche})" if niche else ""
    fallback = {
        "score": _clamp_score(overall),
        "clarity_score": _clamp_score(clarity),
        "engagement_score": _clamp_score(engagement),
        "summary": f"Your title scores {overall}/100. Tightening the hook and clarifying the viewer payoff can boost CTR.",
        "strengths": strengths,
        "improvements": improvements,
        "suggested_titles": [
            f"{base_topic}: Complete Beginner's Guide{niche_suffix}",
            f"5 Mistakes Beginners Make With {base_topic}",
            f"How to Master {base_topic} (Step-by-Step)",
            f"The Simple Way to Succeed at {base_topic} in 2026",
            f"Stop Doing {base_topic} Wrong — Try This Instead",
        ],
    }
    return fallback, True, err

def evaluate_thumbnail(
    video_title,
    thumbnail_text="",
    color_scheme="",
    visual_description="",
    image_metrics=None,
    **api_kwargs,
):
    metrics = image_metrics or {}
    metrics_text = (
        f"Uploaded image metrics: {metrics.get('width')}x{metrics.get('height')} "
        f"(aspect {metrics.get('aspect_ratio')}, 16:9={metrics.get('is_16_9')}, HD={metrics.get('is_hd')}, "
        f"brightness={metrics.get('brightness')}/255, contrast_stddev={metrics.get('contrast')}, "
        f"saturation={metrics.get('saturation')}/255)."
        if metrics
        else "No image file uploaded; evaluating based on planned description."
    )

    system_prompt = (
        "You are PulzTube, a YouTube thumbnail design reviewer for beginner creators. "
        "Return ONLY valid JSON with keys: "
        "score (int 0-100), summary (string), readability_feedback (string), "
        "contrast_feedback (string), clarity_feedback (string), "
        "strengths (list of 3 strings), improvements (list of 4 strings)."
    )
    user_prompt = (
        f"Evaluate this planned YouTube thumbnail:\n"
        f"- Video Title: {video_title}\n"
        f"- Thumbnail Text Overlay: {thumbnail_text or 'None'}\n"
        f"- Color Scheme: {color_scheme or 'Not specified'}\n"
        f"- Visual Layout Description: {visual_description or 'Not provided'}\n"
        f"- {metrics_text}"
    )
    data, err = call_groq_json(system_prompt, user_prompt, **api_kwargs)
    if data:
        return {
            "score": _clamp_score(data.get("score"), 76),
            "summary": str(data.get("summary", "")),
            "readability_feedback": str(data.get("readability_feedback", "")),
            "contrast_feedback": str(data.get("contrast_feedback", "")),
            "clarity_feedback": str(data.get("clarity_feedback", "")),
            "strengths": list(data.get("strengths", []))[:5],
            "improvements": list(data.get("improvements", []))[:5],
            "image_metrics": metrics,
        }, False, None

    score = 68
    strengths = []
    improvements = []

    overlay_words = len(thumbnail_text.split()) if thumbnail_text.strip() else 0
    if 1 <= overlay_words <= 4:
        score += 10
        readability = f"Overlay text ({overlay_words} words) is concise and easy to read at mobile size."
        strengths.append(readability)
    elif overlay_words > 4:
        score -= 6
        readability = f"Overlay text has {overlay_words} words — trim it to 2-4 punchy words so it stays legible on phones."
        improvements.append(readability)
    else:
        readability = "No text overlay specified. If your visual tells the story alone, great; otherwise add 2-3 bold words."

    contrast_fb = "Use complementary high-contrast colors (e.g., bright yellow/white text on a dark background with drop shadow)."
    clarity_fb = "Keep one clear focal subject occupying 40-60% of the frame and avoid cluttering the bottom-right corner (YouTube timestamp)."

    if metrics:
        if metrics.get("is_16_9"):
            score += 6
            strengths.append(f"Image uses YouTube's standard 16:9 aspect ratio ({metrics['width']}x{metrics['height']}).")
        else:
            score -= 8
            improvements.append(f"Image is {metrics['width']}x{metrics['height']} (aspect {metrics['aspect_ratio']}); resize to 1280x720 (16:9).")

        if metrics.get("is_hd"):
            score += 5
            strengths.append("Resolution meets or exceeds YouTube's recommended 1280x720 HD standard.")
        else:
            improvements.append("Export at 1280x720 pixels or higher so the thumbnail stays crisp on TVs and desktop.")

        contrast_val = metrics.get("contrast", 50)
        if contrast_val >= 50:
            score += 6
            contrast_fb = f"Strong measured luminance contrast ({contrast_val}) helps elements stand out in the feed."
            strengths.append(contrast_fb)
        else:
            score -= 5
            contrast_fb = f"Measured contrast is relatively flat ({contrast_val}); increase subject/background separation."
            improvements.append(contrast_fb)

        brightness_val = metrics.get("brightness", 128)
        if brightness_val < 60:
            improvements.append(f"Image is quite dark (brightness {brightness_val}/255); brighten the main subject.")
        elif brightness_val > 215:
            improvements.append(f"Image is very bright (brightness {brightness_val}/255); add darker accents behind text.")
    else:
        improvements.append("Upload a draft thumbnail image (1280x720 JPG/PNG) to get automated resolution and contrast checks.")

    improvements.append("Test your thumbnail zoomed out to 15% width to confirm it is instantly understandable in 1 second.")
    if not strengths:
        strengths.append("Thumbnail concept is aligned with your video title.")

    fallback = {
        "score": _clamp_score(score),
        "summary": f"Thumbnail evaluation for '{video_title}' scored {_clamp_score(score)}/100 on readability, clarity, and contrast.",
        "readability_feedback": readability,
        "contrast_feedback": contrast_fb,
        "clarity_feedback": clarity_fb,
        "strengths": strengths,
        "improvements": improvements,
        "image_metrics": metrics,
    }
    return fallback, True, err

def recommend_keywords(topic, niche="", target_audience="", **api_kwargs):
    system_prompt = (
        "You are PulzTube, a YouTube SEO and discoverability helper for beginner creators. "
        "Return ONLY valid JSON with keys: "
        "score (int 0-100), summary (string), primary_keywords (list of 5 strings), "
        "long_tail_keywords (list of 6 strings), youtube_tags (list of 10 short tag strings), "
        "seo_tips (list of 3 actionable strings)."
    )
    user_prompt = (
        f"Generate YouTube keyword and tag recommendations:\n"
        f"- Video Topic: {topic}\n"
        f"- Niche: {niche or 'General'}\n"
        f"- Target Audience: {target_audience or 'Beginners'}"
    )
    data, err = call_groq_json(system_prompt, user_prompt, **api_kwargs)
    if data:
        return {
            "score": _clamp_score(data.get("score"), 82),
            "summary": str(data.get("summary", "")),
            "primary_keywords": list(data.get("primary_keywords", []))[:8],
            "long_tail_keywords": list(data.get("long_tail_keywords", []))[:8],
            "youtube_tags": list(data.get("youtube_tags", []))[:15],
            "seo_tips": list(data.get("seo_tips", []))[:5],
        }, False, None

    clean_topic = topic.strip()
    clean_niche = (niche or "YouTube").strip()
    audience = (target_audience or "beginners").strip()
    fallback = {
        "score": 80,
        "summary": f"Curated searchable keywords and tags to improve discoverability for '{clean_topic}' in {clean_niche}.",
        "primary_keywords": [
            clean_topic,
            f"{clean_topic} tutorial",
            f"{clean_topic} for {audience}",
            f"{clean_niche} {clean_topic}",
            f"how to {clean_topic}",
        ],
        "long_tail_keywords": [
            f"how to get started with {clean_topic} step by step",
            f"{clean_topic} tips for {audience} in 2026",
            f"common {clean_topic} mistakes to avoid",
            f"best {clean_topic} guide for {clean_niche}",
            f"simple {clean_topic} checklist for {audience}",
            f"{clean_topic} explained simply",
        ],
        "youtube_tags": [
            clean_topic.lower(),
            clean_niche.lower(),
            f"{clean_topic.lower()} guide",
            f"{clean_topic.lower()} tips",
            f"{clean_topic.lower()} tutorial",
            f"{clean_niche.lower()} tips",
            f"{clean_topic.lower()} 2026",
            f"{clean_topic.lower()} for beginners",
            "youtube beginner guide",
            f"learn {clean_topic.lower()}",
        ],
        "seo_tips": [
            f"Place your top primary keyword ('{clean_topic}') near the start of your video title.",
            "Weave 2-3 long-tail keywords naturally into the first two sentences of your video description.",
            "Say your main keyword aloud in the first 30 seconds so YouTube's auto-captions reinforce relevance.",
        ],
    }
    return fallback, True, err

def generate_content_ideas(niche, interests="", content_format="", goal="", **api_kwargs):
    system_prompt = (
        "You are PulzTube, a creative YouTube content strategist for beginner creators. "
        "Return ONLY valid JSON with keys: "
        "summary (string), ideas (list of 5 objects, each with keys: "
        "title, format, hook, description, difficulty)."
    )
    user_prompt = (
        f"Generate 5 actionable YouTube video ideas:\n"
        f"- Niche: {niche}\n"
        f"- Creator Interests / Topics: {interests or 'Beginner-friendly content'}\n"
        f"- Preferred Format: {content_format or 'Mix of Tutorials, Lists, and Shorts'}\n"
        f"- Channel Goal: {goal or 'Grow subscribers and consistency'}"
    )
    data, err = call_groq_json(system_prompt, user_prompt, **api_kwargs)
    if data and isinstance(data.get("ideas"), list) and data["ideas"]:
        cleaned_ideas = []
        for item in data["ideas"][:6]:
            if isinstance(item, dict):
                cleaned_ideas.append({
                    "title": str(item.get("title", "Untitled Idea"))[:200],
                    "format": str(item.get("format", content_format or "Tutorial")),
                    "hook": str(item.get("hook", "")),
                    "description": str(item.get("description", "")),
                    "difficulty": str(item.get("difficulty", "Beginner")),
                })
        if cleaned_ideas:
            return {
                "summary": str(data.get("summary", f"5 tailored video ideas for {niche}.")),
                "ideas": cleaned_ideas,
            }, False, None

    focus = interests.strip() if interests.strip() else niche
    fmt = content_format.strip() if content_format.strip() else "Step-by-Step Tutorial"
    fallback = {
        "summary": f"5 beginner-friendly video ideas tailored for {niche} ({focus}) to keep your Content Planner full.",
        "ideas": [
            {
                "title": f"The Complete Beginner's Guide to {focus} in 2026",
                "format": fmt,
                "hook": f"Start by showing the exact end result viewers will achieve in {focus} within 10 minutes.",
                "description": f"Walk newcomers through the 5 essential steps of {focus} without overwhelming jargon.",
                "difficulty": "Beginner",
            },
            {
                "title": f"5 Mistakes Every Beginner Makes in {niche} (And How to Fix Them)",
                "format": "Listicle / Breakdown",
                "hook": "Call out the #1 most relatable mistake in the first 10 seconds to hook viewers immediately.",
                "description": f"Break down 5 common traps in {niche} with quick, actionable fixes viewers can apply today.",
                "difficulty": "Beginner",
            },
            {
                "title": f"I Tried {focus} for 7 Days — Here's What Actually Worked",
                "format": "Challenge / Case Study",
                "hook": "Tease your biggest surprise from Day 7 before rewinding to Day 1.",
                "description": f"Document a 1-week experiment in {focus}, sharing honest lessons and takeaways.",
                "difficulty": "Intermediate",
            },
            {
                "title": f"Best Free Tools & Setup for {niche} Beginners",
                "format": "Resource Roundup",
                "hook": "Promise a zero-budget starter toolkit viewers can copy right after watching.",
                "description": f"Review 4-5 beginner-friendly tools or habits that make {niche} faster and easier.",
                "difficulty": "Beginner",
            },
            {
                "title": f"60-Second {niche} Quick Tip: Fix This Today",
                "format": "YouTube Short",
                "hook": "Open with a bold on-screen question and deliver the solution within 15 seconds.",
                "description": f"A fast, punchy Short highlighting one high-impact tip in {focus} to attract new subscribers.",
                "difficulty": "Easy",
            },
        ],
    }
    return fallback, True, err

def generate_growth_recommendations(
    niche,
    channel_stats=None,
    goals=None,
    pipeline_counts=None,
    recent_eval_summary="",
    **api_kwargs,
):
    stats = channel_stats or {}
    goals_list = goals or []
    counts = pipeline_counts or {}

    goals_text = (
        "; ".join(
            f"{g['title']} ({g['current_value']}/{g['target_value']} {g['unit']}, {g['status']})"
            for g in goals_list
        )
        if goals_list
        else "No personal goals set yet"
    )

    system_prompt = (
        "You are PulzTube, a personal YouTube growth advisor for beginner creators. "
        "Return ONLY valid JSON with keys: "
        "score (int 0-100), summary (string), priority_focus (string), "
        "recommendations (list of 4 objects, each with keys: area, title, action, expected_impact), "
        "next_week_plan (list of 3 concrete tasks)."
    )
    user_prompt = (
        f"Create personalized YouTube growth recommendations:\n"
        f"- Niche: {niche or 'General'}\n"
        f"- Public Channel Stats: {stats.get('subscriber_count', 0)} subscribers, "
        f"{stats.get('video_count', 0)} videos, {stats.get('view_count', 0)} total views\n"
        f"- Creator Goals: {goals_text}\n"
        f"- Content Pipeline: {counts}\n"
        f"- Recent Evaluation Context: {recent_eval_summary or 'None yet'}"
    )
    data, err = call_groq_json(system_prompt, user_prompt, **api_kwargs)
    if data and isinstance(data.get("recommendations"), list) and data["recommendations"]:
        recs = []
        for r in data["recommendations"][:5]:
            if isinstance(r, dict):
                recs.append({
                    "area": str(r.get("area", "Growth")),
                    "title": str(r.get("title", "Action Item")),
                    "action": str(r.get("action", "")),
                    "expected_impact": str(r.get("expected_impact", "")),
                })
        if recs:
            return {
                "score": _clamp_score(data.get("score"), 80),
                "summary": str(data.get("summary", "")),
                "priority_focus": str(data.get("priority_focus", "Upload consistency and packaging")),
                "recommendations": recs,
                "next_week_plan": list(data.get("next_week_plan", []))[:5],
            }, False, None

    subs = stats.get("subscriber_count", 0)
    published = counts.get("PUBLISHED", 0)
    in_progress = sum(counts.get(k, 0) for k in ("IDEA", "PLANNING", "RECORDING", "EDITING", "READY"))
    goal_title = goals_list[0]["title"] if goals_list else "Publish consistently every week"

    recs = [
        {
            "area": "Goal Alignment",
            "title": f"Break '{goal_title}' into Weekly Checkpoints",
            "action": "Schedule a fixed weekly filming and editing block in the Upload Schedule Manager so your active goal moves forward every week.",
            "expected_impact": "Higher goal completion rate and stronger consistency streaks.",
        },
        {
            "area": "Pipeline Momentum",
            "title": "Advance In-Progress Videos to Scheduled" if in_progress else "Fill Your Content Pipeline",
            "action": (
                f"You have {in_progress} video(s) in progress. Pick the closest one to Ready and lock in a target upload date."
                if in_progress
                else f"Use the Content Idea Generator to add 3 new {niche or 'channel'} ideas into your Content Planner."
            ),
            "expected_impact": "Eliminates last-minute scrambling and prevents missed upload days.",
        },
        {
            "area": "Packaging (CTR)",
            "title": "Pre-Test Titles & Thumbnails Before Recording",
            "action": "Run every planned video through the Title Evaluation and Thumbnail Evaluation tools before you film.",
            "expected_impact": "Clearer video positioning and stronger click-through rates from browse and search.",
        },
        {
            "area": "Discoverability",
            "title": "Build Searchable Evergreen Pillars",
            "action": f"Target beginner search queries in {niche or 'your niche'} using the Keyword & Tag Recommendations tool (especially effective at {subs:,} subscribers).",
            "expected_impact": "Consistent organic discovery even when you are between uploads.",
        },
    ]

    score = min(92, 68 + (8 if goals_list else 0) + (8 if published > 0 else 0) + (6 if subs > 0 else 0))
    fallback = {
        "score": score,
        "summary": (
            f"Personalized growth roadmap for your {niche or 'YouTube'} channel "
            f"({subs:,} subscribers, {published} published in planner, {len(goals_list)} active goal(s))."
        ),
        "priority_focus": "Consistent weekly uploads paired with pre-validated titles and thumbnails.",
        "recommendations": recs,
        "next_week_plan": [
            "Finalize the title and thumbnail concept for your next upcoming video.",
            "Move at least one video forward by 2 stages in the 7-stage Content Planner.",
            "Log progress on your active creator goal and review any overdue reminders.",
        ],
    }
    return fallback, True, err
