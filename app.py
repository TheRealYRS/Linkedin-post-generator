import os
import re
import requests
import random
from bs4 import BeautifulSoup
import google.generativeai as genai
from flask import Flask, request, jsonify, render_template
from dotenv import load_dotenv
from googlesearch import search
from collections import deque

# Load environment variables from .env file
load_dotenv()

# Configure the Gemini API
try:
    genai.configure(api_key=os.environ["GEMINI_API_KEY"])
except KeyError:
    print("Error: GEMINI_API_KEY not found. Please set it in your .env file.")
    exit()

# Create a Gemini model instance
model = genai.GenerativeModel('gemini-1.5-flash')

app = Flask(__name__)

# --- UPGRADED: Keyword-based cache to block specific numbers ---
used_keywords_cache = deque(maxlen=25)

def convert_to_bold_unicode(text):
    """
    Converts markdown-style bolding (**text**) to Unicode bold characters.
    """
    bold_map = {
        'a': '𝐚', 'b': '𝐛', 'c': '𝐜', 'd': '𝐝', 'e': '𝐞', 'f': '𝐟', 'g': '𝐠', 'h': '𝐡', 'i': '𝐢',
        'j': '𝐣', 'k': '𝐤', 'l': '𝐥', 'm': '𝐦', 'n': '𝐧', 'o': '𝐨', 'p': '𝐩', 'q': '𝐪', 'r': '𝐫',
        's': '𝐬', 't': '𝐭', 'u': '𝐮', 'v': '𝐯', 'w': '𝐰', 'x': '𝐱', 'y': '𝐲', 'z': '𝐳',
        'A': '𝐀', 'B': '𝐁', 'C': '𝐂', 'D': '𝐃', 'E': '𝐄', 'F': '𝐅', 'G': '𝐆', 'H': '𝐇', 'I': '𝐈',
        'J': '𝐉', 'K': '𝐊', 'L': '𝐋', 'M': '𝐌', 'N': '𝐍', 'O': '𝐎', 'P': '𝐏', 'Q': '𝐐', 'R': '�',
        'S': '𝐒', 'T': '𝐓', 'U': '𝐔', 'V': '𝐕', 'W': '𝐖', 'X': '𝐗', 'Y': '𝐘', 'Z': '𝐙',
        '0': '𝟎', '1': '𝟏', '2': '𝟐', '3': '𝟑', '4': '𝟒', '5': '𝟓', '6': '𝟔', '7': '𝟕', '8': '𝟖', '9': '𝟗'
    }

    def replace_bold(match):
        original_text = match.group(1)
        bold_text = ''.join(bold_map.get(char, char) for char in original_text)
        return bold_text

    return re.sub(r'\*\*(.*?)\*\*', replace_bold, text)


def extract_keywords(text):
    """Extracts and normalizes key numerical data points from a string."""
    keywords = re.findall(r'(\$[\d,.]+\s?(?:billion|million)|[\d.]+\s?%|CAGR of [\d.]+%?|[\d,]+\s?(?:jobs|roles|professionals))', text, re.IGNORECASE)
    
    normalized_keywords = []
    for kw in keywords:
        # Normalize: remove spaces, $, and make lowercase
        norm_kw = re.sub(r'[^a-z0-9]', '', kw.lower())
        normalized_keywords.append(norm_kw)
    return normalized_keywords

def scrape_statistic(topic):
    """
    Performs an iterative, multi-profile search to find a unique statistic.
    """
    # --- NEW: Iterative Topic Hunting Profiles ---
    search_profiles = [
        {'name': 'Growth Rate', 'query': f"India {topic} industry growth rate CAGR report", 'pattern': r'CAGR of [\d.]+%|projected to grow by [\d.]+%|growth of [\d.]+%'},
        {'name': 'Market Value', 'query': f"latest {topic} market value or size India report", 'pattern': r'\$[\d,.]+\s?(billion|million)'},
        {'name': 'Jobs/Hiring', 'query': f"hiring trends and job creation in {topic} India statistics", 'pattern': r'[\d,]+\s?(?:jobs|roles|professionals)|hiring growth of [\d.]+%'},
        {'name': 'Future Projection', 'query': f"future of {topic} in India by 2030 statistics", 'pattern': r'projected to reach|expected to be worth'}
    ]
    random.shuffle(search_profiles)

    for profile in search_profiles:
        print(f"\n--- Starting Mission: Find a unique '{profile['name']}' ---")
        try:
            search_results = list(search(profile['query'], num_results=3, lang="en", stop=3))
            if not search_results:
                continue

            potential_stats = []
            for url in search_results:
                try:
                    headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'}
                    response = requests.get(url, headers=headers, timeout=10)
                    response.raise_for_status()
                    
                    soup = BeautifulSoup(response.text, 'html.parser')
                    paragraphs = soup.find_all('p')
                    for p in paragraphs:
                        text = p.get_text()
                        if re.search(profile['pattern'], text, re.IGNORECASE):
                            potential_stats.append(text.strip())
                except Exception:
                    continue
            
            # Now check the found stats for uniqueness
            unique_new_stats = []
            for stat in list(set(potential_stats)):
                stat_keywords = extract_keywords(stat)
                if stat_keywords and not any(kw in used_keywords_cache for kw in stat_keywords):
                    unique_new_stats.append(stat)
            
            if unique_new_stats:
                chosen_stat = random.choice(unique_new_stats)
                chosen_keywords = extract_keywords(chosen_stat)
                
                print(f"Success! Found unique statistic: {chosen_stat}")
                print(f"Adding keywords to cache: {chosen_keywords}")
                for kw in chosen_keywords:
                    used_keywords_cache.append(kw)
                
                source_match = re.search(r'(according to|as per|report by)\s+([A-Z][a-zA-Z\s,]+)', chosen_stat, re.IGNORECASE)
                source = source_match.group(2).strip().replace(',', '') if source_match else "a recent industry analysis"
                return f"According to {source}, a key finding shows that \"{chosen_stat}\""

        except Exception as e:
            print(f"Search mission '{profile['name']}' failed: {e}")
            continue

    print("\n--- All missions failed to find a unique quantitative stat. Switching to qualitative post. ---")
    return "QUALITATIVE_TREND_POST"


@app.route('/')
def index():
    return render_template('index.html')

@app.route('/generate_post', methods=['POST'])
def generate_post():
    data = request.get_json()
    topic = data.get('topic')

    if not topic:
        return jsonify({'error': 'Topic is required.'}), 400

    try:
        statistic_to_include = scrape_statistic(topic)
        
        # --- NEW: Random Hook Style Selection ---
        hook_styles = [
            "Start with a bold, contrarian statement that challenges a common assumption about this topic.",
            "Begin with a short, relatable anecdote about how this topic is changing daily life or business in India.",
            "Open with a surprising or little-known fact about this topic.",
            "Start by directly addressing a specific audience (e.g., 'For every marketing leader in India...') and posing a direct challenge.",
            "Begin by painting a picture of the future, describing what the landscape for this topic in India will look like in 5 years.",
            "Open with a strong, thought-provoking question that makes the reader pause and think."
        ]
        random_hook_instruction = random.choice(hook_styles)
        
        if statistic_to_include == "QUALITATIVE_TREND_POST":
            prompt = f"""
            **Objective:** Create a compelling and insightful LinkedIn post for the Indian market on the topic of '{topic}'.

            **Opening Style:** {random_hook_instruction}

            **Instruction:** Do **not** use any specific numbers, percentages, or market values (like $, billion, million, %, CAGR). Instead, focus on a **qualitative trend**. 
            
            Examples of qualitative trends for inspiration:
            - The growing importance of data literacy in the Indian workforce.
            - The shift towards ethical AI and responsible data handling in Indian companies.
            - The rise of cloud-based analytics platforms for SMEs in India.

            **Post Structure:**
            - **Hook:** Follow the 'Opening Style' instruction above to create a unique hook.
            - **Body:** Discuss the trend, its impact, and why it matters for professionals in India.
            - **Engage:** End with a question to encourage discussion.
            - **Formatting:** Use LinkedIn-friendly formatting and include 3-5 relevant hashtags.
            """
        else:
            prompt = f"""
            **Objective:** Create a compelling and insightful LinkedIn post for the Indian market on the topic of '{topic}'.

            **Opening Style:** {random_hook_instruction} You can relate the opening to the statistic provided below.

            **Mandatory Requirement:** You **must** integrate the following specific data point into your post. Rephrase it naturally for flow, but the core data and source must be used accurately.

            **Statistic to Include:**
            - {statistic_to_include}

            **Instructions for the Post:**
            - **Hook:** Follow the 'Opening Style' instruction above to create a unique hook.
            - **Body:** Weave the statistic into a narrative about its impact on the Indian market.
            - **Actionable Insights:** Provide clear takeaways for the reader.
            - **Engage:** End with a question to encourage discussion.
            - **Formatting:** Use LinkedIn-friendly formatting and include 3-5 relevant hashtags.
            """

        print(f"Generating post with new prompt strategy... \nRandom Hook: {random_hook_instruction}")
        response = model.generate_content(prompt)
        post_text = response.text.strip()
        
        formatted_text = convert_to_bold_unicode(post_text)

        return jsonify({'post': formatted_text})

    except Exception as e:
        print(f"Error generating post: {e}")
        return jsonify({'error': 'Failed to generate post.'}), 500

if __name__ == '__main__':
    app.run(debug=True)