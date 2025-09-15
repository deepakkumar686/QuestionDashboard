# app.py
import streamlit as st
import json
from db_connection import fetch_all_questions, fetch_difficulty_stats, fetch_standard_attributes, fetch_external_ids_by_question_type, fetch_question_difficulties, fetch_questions_by_ids, get_question_type_for_id, fetch_difficulties_by_question_ids, deactivate_questions_by_ids, fetch_difficulty_table_summary, fetch_standard_details_by_external_id, update_nsb_hard_override, update_sb_hard_override, fetch_multiple_standard_details, fetch_question_status_by_ids, activate_questions_by_ids, update_mcq_nsb_easy_override, update_mcq_nsb_medium_override, update_mcq_nsb_hard_override, update_mcq_nsb_remove_override, update_mcq_sb_easy_override, update_mcq_sb_medium_override, update_mcq_sb_hard_override, update_mcq_sb_remove_override, fetch_questions_by_standard_name_and_type, update_nsb_medium_override, update_sb_medium_override, fetch_question_content_by_id, update_question_content_by_id, fetch_standard_attributes_by_type, update_standard_attribute_value, update_standard_attribute_properties, fetch_questions_by_standard_and_config, fetch_questions_by_ids_direct, fetch_target_data, update_target_data, fetch_lo_based_data, fetch_inactive_lo_data, update_lo_status
import random
import io
import openai
import os
import webbrowser
import time
import re
import requests
from typing import List, Dict

# Set page config at the very beginning
st.set_page_config(
    page_title="Question Validator",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Initialize OpenAI client
openai.api_key = os.getenv("OPENAI_API_KEY")

# Clear any proxy-related environment variables that might interfere with OpenAI client
proxy_vars = ['HTTP_PROXY', 'HTTPS_PROXY', 'http_proxy', 'https_proxy']
for var in proxy_vars:
    if var in os.environ:
        del os.environ[var]

# Langfuse Configuration (placeholders - replace with actual values)
LANGFUSE_CONFIG = {
    "secret_key": os.getenv("LANGFUSE_SECRET_KEY", "SECRET_KEY_HERE"),
    "public_key": os.getenv("LANGFUSE_PUBLIC_KEY", "PUBLIC_KEY_HERE"),
    "host": os.getenv("LANGFUSE_HOST", "URLLINK_HERE")
}

def fetch_langfuse_prompts():
    """Fetch prompts from Langfuse API."""
    try:
        headers = {
            "Authorization": f"Bearer {LANGFUSE_CONFIG['secret_key']}",
            "Content-Type": "application/json"
        }
        
        # Fetch prompts from Langfuse - try different endpoints
        endpoints = [
            "/api/public/prompts",
            "/api/public/prompt",
            "/api/prompts",
            "/api/prompt"
        ]
        
        for endpoint in endpoints:
            try:
                response = requests.get(
                    f"{LANGFUSE_CONFIG['host']}{endpoint}",
                    headers=headers,
                    timeout=30
                )
                
                if response.status_code == 200:
                    data = response.json()
                    # Handle different response formats
                    if isinstance(data, list):
                        return data
                    elif isinstance(data, dict) and 'data' in data:
                        return data['data']
                    elif isinstance(data, dict) and 'prompts' in data:
                        return data['prompts']
                    else:
                        return [data] if data else []
                        
            except requests.exceptions.RequestException:
                continue
        
        # If no endpoint worked, show error
        st.error("Failed to fetch prompts from Langfuse. Please check your configuration and API endpoints.")
        return []
        
    except Exception as e:
        st.error(f"Error connecting to Langfuse: {str(e)}")
        return []

def download_prompt_as_txt(prompt_data):
    """Create a downloadable text file of prompt data."""
    output = io.StringIO()
    
    output.write("=" * 80 + "\n")
    output.write("PROMPT DETAILS\n")
    output.write("=" * 80 + "\n\n")
    
    # Write prompt information
    output.write(f"Prompt Name: {prompt_data.get('name', 'N/A')}\n")
    output.write(f"Prompt ID: {prompt_data.get('id', 'N/A')}\n")
    output.write(f"Created: {prompt_data.get('created_at', 'N/A')}\n")
    output.write(f"Updated: {prompt_data.get('updated_at', 'N/A')}\n")
    output.write(f"Tags: {', '.join(prompt_data.get('tags', []))}\n\n")
    
    # Write prompt content
    output.write("PROMPT CONTENT:\n")
    output.write("-" * 40 + "\n")
    output.write(prompt_data.get('prompt', 'No content available') + "\n\n")
    
    # Write any additional metadata
    if 'metadata' in prompt_data:
        output.write("METADATA:\n")
        output.write("-" * 40 + "\n")
        output.write(json.dumps(prompt_data['metadata'], indent=2) + "\n\n")
    
    output.write("=" * 80 + "\n")
    output.write("End of Prompt\n")
    output.write("=" * 80 + "\n")
    
    return output.getvalue().encode('utf-8')

def get_prompt_files():
    """Get list of prompt files in the current directory."""
    return [f for f in os.listdir('.') if f.endswith('.txt')]

def read_prompt_file(filename: str) -> str:
    """Read prompt from a file."""
    encodings = ['utf-8', 'utf-8-sig', 'latin1', 'cp1252']
    
    for encoding in encodings:
        try:
            with open(filename, 'r', encoding=encoding) as f:
                return f.read()
        except UnicodeDecodeError:
            continue
        except Exception as e:
            st.error(f"Error reading prompt file: {str(e)}")
            return ""
    
    st.error(f"Could not read file {filename} with any of the supported encodings")
    return ""

def parse_analysis_output(text: str) -> Dict:
    """Parse the LLM output into structured fields."""
    import re
    result = {}
    # Patterns for each field
    patterns = {
        'grade_appropriateness': r'Grade Appropriateness:\s*([✅❌][^\n]*)',
        'instruction_clarity': r'Instruction Clarity:\s*([✅❌][^\n]*)',
        'difficulty': r'Difficulty:\s*([🟢🟡🔴][^\n]*)',
        'explanation': r'Explanation:\s*([\s\S]*?)\n\s*Verdict:',
        'verdict': r'Verdict:\s*([✅❌][^\n]*)',
    }
    for key, pat in patterns.items():
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            result[key] = m.group(1).strip()
        else:
            result[key] = ''
    return result

def analyze_question(question_text: str, prompt_text: str, attributes: List[Dict]) -> Dict:
    """Analyze question using LLM to determine grade appropriateness, clarity, difficulty, and verdict."""
    if not openai.api_key:
        st.error("OpenAI API key not found. Please set the OPENAI_API_KEY environment variable.")
        return {}

    # Prepare context from attributes
    learning_objectives = [attr['attribute_value'] for attr in attributes if attr['attribute_type'] == 'LearningObjective']
    assessment_boundaries = [attr['attribute_value'] for attr in attributes if attr['attribute_type'] == 'AssessmentBoundary']
    examples = [attr['attribute_value'] for attr in attributes if attr['attribute_type'] == 'Example']
    direct_instructions = [attr['attribute_value'] for attr in attributes if attr['attribute_type'] == 'DirectInstruction']

    context = {
        "learning_objectives": learning_objectives,
        "assessment_boundaries": assessment_boundaries,
        "examples": examples,
        "direct_instructions": direct_instructions,
        "prompt": prompt_text
    }

    # New expert prompt
    expert_prompt = '''You are an expert 6th-grade math faculty.
I will give you a screenshot or text of a math question designed for Grade 6 students.
Your task is to evaluate whether the question is suitable for 6th graders using the following format strictly:

Grade Appropriateness: ✅ Pass / ❌ Fail
Instruction Clarity: ✅ Pass / ❌ Fail
Difficulty: 🟢 Low / 🟡 Medium / 🔴 High

Explanation:
[4–5 lines explaining whether the logic, operations, or structure are suitable or misleading.]

Verdict: ✅ Pass / ❌ Fail
Do not explain individual answer options.
Only include explanation under the Explanation field.
Keep it concise and objective.'''

    # Initialize OpenAI client with explicit configuration to avoid proxy issues
    import httpx
    client = openai.OpenAI(
        api_key=os.getenv("OPENAI_API_KEY"),
        base_url="https://api.openai.com/v1",
        http_client=httpx.Client(
            timeout=httpx.Timeout(30.0),
            limits=httpx.Limits(max_keepalive_connections=5, max_connections=10)
        )
    )

    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": expert_prompt},
                {"role": "user", "content": f"Question: {question_text}\n\nContext: {json.dumps(context)}"}
            ]
        )
        result_text = response.choices[0].message.content
        # Parse the output into fields
        result = parse_analysis_output(result_text)
        result['raw_output'] = result_text
        return result
    except Exception as e:
        return {
            "error": f"Failed to analyze question: {str(e)}"
        }

def validate_duplicates(questions: List[Dict], prompt: str) -> Dict:
    """Validate questions for duplicates using ChatGPT."""
    if not openai.api_key:
        st.error("OpenAI API key not found. Please set the OPENAI_API_KEY environment variable.")
        return {}
    
    results = {}
    total = len(questions)
    
    # Create a progress bar
    progress_bar = st.progress(0)
    status_text = st.empty()
    
    # Initialize OpenAI client with explicit configuration to avoid proxy issues
    import httpx
    client = openai.OpenAI(
        api_key=os.getenv("OPENAI_API_KEY"),
        base_url="https://api.openai.com/v1",
        http_client=httpx.Client(
            timeout=httpx.Timeout(30.0),
            limits=httpx.Limits(max_keepalive_connections=5, max_connections=10)
        )
    )
    
    # Extract questions from content
    st.session_state.processed_questions = []
    for q in questions:
        try:
            content = json.loads(q['content'])
            question_text = content.get('question', '')
            st.session_state.processed_questions.append({
                'id': q['id'],
                'question': question_text
            })
        except json.JSONDecodeError:
            st.warning(f"Could not parse content for question ID: {q['id']}")
            continue
    
    for idx, question in enumerate(st.session_state.processed_questions):
        status_text.text(f"Processing question {idx + 1} of {total}")
        
        try:
            # Prepare the prompt with the current question and all other questions
            other_questions = [q for q in st.session_state.processed_questions if q['id'] != question['id']]
            prompt_with_context = f"{prompt}\n\nSelected Question: {question['question']}\n\nOther Questions: {json.dumps([q['question'] for q in other_questions])}"
            
            # Call OpenAI API using the new format
            response = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": "You are a helpful assistant that validates questions for duplicates. Always respond with a valid JSON object containing 'passed' (boolean) and 'reason' (string) fields."},
                    {"role": "user", "content": prompt_with_context}
                ],
                response_format={ "type": "json_object" }
            )
            
            # Parse the response using the new format
            try:
                result = json.loads(response.choices[0].message.content)
                if not isinstance(result, dict) or 'passed' not in result or 'reason' not in result:
                    result = {
                        "passed": False,
                        "reason": "Invalid response format from API"
                    }
            except json.JSONDecodeError:
                result = {
                    "passed": False,
                    "reason": "Failed to parse API response as JSON"
                }
            
            results[question['id']] = result
            
        except Exception as e:
            results[question['id']] = {
                "passed": False,
                "reason": f"Error during validation: {str(e)}"
            }
        
        # Update progress
        progress_bar.progress((idx + 1) / total)
    
    return results

def download_duplicate_results(results: Dict) -> bytes:
    """Create a downloadable CSV of duplicate check results."""
    output = io.StringIO()
    output.write("Question ID,Passed,Reason\n")
    
    for question_id, result in results.items():
        output.write(f"{question_id},{result['passed']},{result['reason']}\n")
    
    return output.getvalue().encode('utf-8')

def download_standard_details(standard_details: List[Dict], external_id: str) -> bytes:
    """Create a downloadable text file of standard details."""
    output = io.StringIO()
    
    if not standard_details:
        return "No standard details found.".encode('utf-8')
    
    # Header
    output.write("=" * 80 + "\n")
    output.write("STANDARD DETAILS REPORT\n")
    output.write("=" * 80 + "\n\n")
    
    # Standard Information
    output.write("STANDARD INFORMATION\n")
    output.write("-" * 40 + "\n")
    output.write(f"External ID: {external_id}\n")
    output.write(f"Description: {standard_details[0]['standard_description']}\n")
    output.write(f"Standard ID: {standard_details[0]['standard_id']}\n\n")
    
    # Group attributes by type
    attributes_by_type = {}
    for item in standard_details:
        attr_type = item['attribute_type']
        if attr_type not in attributes_by_type:
            attributes_by_type[attr_type] = []
        attributes_by_type[attr_type].append(item)
    
    # Display attributes by type
    for attr_type in ['AssessmentBoundary', 'DifficultyDefinition', 'LearningObjective']:
        if attr_type in attributes_by_type:
            output.write(f"{attr_type.upper()}\n")
            output.write("-" * len(attr_type) + "\n")
            for item in attributes_by_type[attr_type]:
                output.write(f"• {item['attribute_value']}\n")
                if item['attribute_properties']:
                    output.write(f"  Properties: {json.dumps(item['attribute_properties'], indent=2)}\n")
            output.write("\n")
    
    # Display any other attribute types
    for attr_type, items in attributes_by_type.items():
        if attr_type not in ['AssessmentBoundary', 'DifficultyDefinition', 'LearningObjective']:
            output.write(f"{attr_type.upper()}\n")
            output.write("-" * len(attr_type) + "\n")
            for item in items:
                output.write(f"• {item['attribute_value']}\n")
                if item['attribute_properties']:
                    output.write(f"  Properties: {json.dumps(item['attribute_properties'], indent=2)}\n")
            output.write("\n")
    
    output.write("=" * 80 + "\n")
    output.write("End of Report\n")
    output.write("=" * 80 + "\n")
    
    return output.getvalue().encode('utf-8')

def analyze_gap(standard_details: List[Dict], issue: str) -> Dict:
    """Analyze gap using OpenAI to determine if there are reasons for difficulty level gaps."""
    if not openai.api_key:
        st.error("OpenAI API key not found. Please set the OPENAI_API_KEY environment variable.")
        return {}

    # Extract data from standard details
    standard_description = ""
    assessment_boundaries = []
    tasks = []
    difficulty_definitions = {}
    
    for item in standard_details:
        if item['attribute_type'] == 'AssessmentBoundary':
            assessment_boundaries.append(item['attribute_value'])
        elif item['attribute_type'] == 'Task':
            tasks.append(item['attribute_value'])
        elif item['attribute_type'] == 'DifficultyDefinition':
            difficulty_level = item['attribute_value']  # Easy, Medium, Hard
            difficulty_definitions[difficulty_level] = item['attribute_properties']
    
    # Get standard description from first item
    if standard_details:
        standard_description = standard_details[0]['standard_description']
    
    # Format the data for the prompt
    assessment_boundary_text = "\n".join(assessment_boundaries) if assessment_boundaries else "None specified"
    tasks_text = "\n".join(tasks) if tasks else "None specified"
    
    # Format difficulty definitions
    difficulty_text = ""
    for level in ['Easy', 'Medium', 'Hard']:
        if level in difficulty_definitions:
            props = difficulty_definitions[level]
            difficulty_text += f"{level}:\n{json.dumps(props, indent=2)}\n\n"
    
    # Create the prompt
    prompt = f"""Based on the standard description, tasks, assessment boundary, and difficulty level definitions I provide you, is there a reason why one or more difficulty levels would be tough to generate questions for?

#Issue : {issue}

# INPUTS
Standard: {standard_description}
Assessment Boundary:
{assessment_boundary_text}
Tasks:
{tasks_text}
Difficulty Level Definitions:
{difficulty_text}

# OUTPUT
Output either "yes" or "no" if there are elements present in these fields that would specifically cause gaps in difficulty levels of questions generated using these inputs. State what specifically could cause the gaps.

Then, provide an updated difficulty level definition for easy, medium, and hard that would work in generating questions at all difficulty levels. They need to be within the assessment boundary and standard description, as well as possible to generate with the tasks. They should also be concise.

IMPORTANT: Format your response with the following structure:

## Gap Analysis
[Your analysis of whether gaps exist and why]

## Difficulty Level Definitions Comparison

| Difficulty Level | Current Definition | Suggested Definition |
|------------------|-------------------|---------------------|
| Easy | [Current Easy definition from the database] | [Your suggested Easy definition] |
| Medium | [Current Medium definition from the database] | [Your suggested Medium definition] |
| Hard | [Current Hard definition from the database] | [Your suggested Hard definition] |

## Additional Recommendations
[Any suggestions for Learning Objective Changes and Standard Description Changes, but NOT Assessment Boundaries]

Keep the output format clean and easy to understand, make it concise.
Ensure the output is tabled and professional.

Also include the standard description, Learning Objectives and assessment boundaries in the later rows after the difficulty adjustment so that it will be easy to understand when all are together.

Ensure the suggestion is within the assessment boundaries, as these are the rules we need to follow mandatorily.
You can still suggest Learning Objective Changes and Standard Description Changes but not the Assessment Boundaries."""

    # Initialize OpenAI client with explicit configuration to avoid proxy issues
    import httpx
    client = openai.OpenAI(
        api_key=os.getenv("OPENAI_API_KEY"),
        base_url="https://api.openai.com/v1",
        http_client=httpx.Client(
            timeout=httpx.Timeout(30.0),
            limits=httpx.Limits(max_keepalive_connections=5, max_connections=10)
        )
    )

    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "You are an expert educational content analyst specializing in question generation and difficulty assessment."},
                {"role": "user", "content": prompt}
            ]
        )
        result_text = response.choices[0].message.content
        return {
            "analysis": result_text,
            "raw_output": result_text
        }
    except Exception as e:
        return {
            "error": f"Failed to analyze gap: {str(e)}"
        }

def analyze_bulk_gaps(standards_list: List[str]) -> List[Dict]:
    """Analyze gaps for multiple standards using OpenAI."""
    if not openai.api_key:
        st.error("OpenAI API key not found. Please set the OPENAI_API_KEY environment variable.")
        return []

    # Fetch all standards data at once using the new function
    all_standards_data = fetch_multiple_standard_details(standards_list)
    
    # Group data by external_id
    standards_by_external_id = {}
    for item in all_standards_data:
        external_id = item['standard_external_id']
        if external_id not in standards_by_external_id:
            standards_by_external_id[external_id] = []
        standards_by_external_id[external_id].append(item)
    
    results = []
    total = len(standards_list)
    
    # Create a progress bar
    progress_bar = st.progress(0)
    status_text = st.empty()
    
    # Initialize OpenAI client with explicit configuration to avoid proxy issues
    import httpx
    client = openai.OpenAI(
        api_key=os.getenv("OPENAI_API_KEY"),
        base_url="https://api.openai.com/v1",
        http_client=httpx.Client(
            timeout=httpx.Timeout(30.0),
            limits=httpx.Limits(max_keepalive_connections=5, max_connections=10)
        )
    )
    
    for idx, standard_name in enumerate(standards_list):
        status_text.text(f"Analyzing standard {idx + 1} of {total}: {standard_name}")
        
        try:
            # Get standard details from the fetched data
            standard_details = standards_by_external_id.get(standard_name, [])
            
            if not standard_details:
                results.append({
                    "sno": idx + 1,
                    "standard_name": standard_name,
                    "standard_id": "Not found",
                    "output": "No",
                    "issue": "Standard not found in database",
                    "where_is_issue": "Database lookup",
                    "current_difficulty_matrix": "N/A",
                    "updated_difficulty": "N/A",
                    "stimulus": "N/A"
                })
                continue
            
            # Extract data from standard details
            standard_description = standard_details[0]['standard_description']
            standard_id = standard_details[0]['standard_id']
            
            assessment_boundaries = []
            learning_objectives = []
            difficulty_definitions = {}
            direct_instructions = []
            
            for item in standard_details:
                if item['attribute_type'] == 'AssessmentBoundary':
                    assessment_boundaries.append(item['attribute_value'])
                elif item['attribute_type'] == 'LearningObjective':
                    learning_objectives.append(item['attribute_value'])
                elif item['attribute_type'] == 'DifficultyDefinition':
                    difficulty_level = item['attribute_value']  # Easy, Medium, Hard
                    difficulty_definitions[difficulty_level] = item['attribute_properties']
                elif item['attribute_type'] == 'DirectInstruction':
                    direct_instructions.append(item['attribute_value'])
            
            # Format the data for the prompt
            assessment_boundary_text = "\n".join(assessment_boundaries) if assessment_boundaries else "None specified"
            learning_objectives_text = "\n".join(learning_objectives) if learning_objectives else "None specified"
            direct_instructions_text = "\n".join(direct_instructions) if direct_instructions else "None specified"
            
            # Format difficulty definitions
            difficulty_text = ""
            for level in ['Easy', 'Medium', 'Hard']:
                if level in difficulty_definitions:
                    props = difficulty_definitions[level]
                    difficulty_text += f"{level}:\n{json.dumps(props, indent=2)}\n\n"
            
            # Create the prompt
            prompt = f"""Consider you are the best Analyst and Gaps identifier.
I have used few standards and rules to generate questions using llms. 

Based on the standard description, tasks, assessment boundary, and difficulty level definitions I provide you, is there a reason why one or more difficulty levels would be tough to generate questions for?  

# INPUTS
Standard: {standard_description}
Assessment Boundary:
{assessment_boundary_text}
Learning Objectives: 
{learning_objectives_text}
Direct Instructions:
{direct_instructions_text}
Difficulty Level Definitions:
{difficulty_text}

# OUTPUT
Output either "yes" or "no" if there are elements present in these fields that would specifically cause gaps in difficulty levels of questions generated using these inputs. State what specifically could cause the gaps.

Then, provide an updated difficulty level definition for easy, medium, and hard that would work in generating questions at all difficulty levels. They need to be within the assessment boundary and standard description, as well as possible to generate with the tasks. They should also be concise.

Format your response as a JSON object with the following structure:
{{
    "output": "yes/no",
    "issue": "description of the issue",
    "where_is_issue": "specific location of the issue",
    "current_difficulty_matrix": "current difficulty definitions",
    "updated_difficulty": "JSON object with updated difficulty definitions",
    "stimulus": "analysis of stimulus function and any related problems"
}}"""

            # Call OpenAI API
            response = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": "You are an expert educational content analyst specializing in question generation and difficulty assessment. Always respond with valid JSON."},
                    {"role": "user", "content": prompt}
                ],
                response_format={ "type": "json_object" }
            )
            
            # Parse the response
            try:
                result = json.loads(response.choices[0].message.content)
                results.append({
                    "sno": idx + 1,
                    "standard_name": standard_name,
                    "standard_id": standard_id,
                    "output": result.get("output", "No"),
                    "issue": result.get("issue", "No issues found"),
                    "where_is_issue": result.get("where_is_issue", "N/A"),
                    "current_difficulty_matrix": result.get("current_difficulty_matrix", "N/A"),
                    "updated_difficulty": result.get("updated_difficulty", "N/A"),
                    "stimulus": result.get("stimulus", "N/A")
                })
            except json.JSONDecodeError:
                results.append({
                    "sno": idx + 1,
                    "standard_name": standard_name,
                    "standard_id": standard_id,
                    "output": "Error",
                    "issue": "Failed to parse AI response",
                    "where_is_issue": "Response parsing",
                    "current_difficulty_matrix": "N/A",
                    "updated_difficulty": "N/A",
                    "stimulus": "N/A"
                })
                
        except Exception as e:
            results.append({
                "sno": idx + 1,
                "standard_name": standard_name,
                "standard_id": "Error",
                "output": "Error",
                "issue": f"Error during analysis: {str(e)}",
                "where_is_issue": "Analysis process",
                "current_difficulty_matrix": "N/A",
                "updated_difficulty": "N/A",
                "stimulus": "N/A"
            })
        
        # Update progress
        progress_bar.progress((idx + 1) / total)
    
    return results

def analyze_duplicates_with_prompt(questions_data: List[Dict]) -> Dict:
    """Analyze duplicates using the provided prompt, only using question text and ID."""
    if not openai.api_key:
        st.error("OpenAI API key not found. Please set the OPENAI_API_KEY environment variable.")
        return {}

    # Prepare the data for the prompt (only question text and ID)
    data_for_analysis = ""
    for question in questions_data:
        data_for_analysis += f"Generated Content ID: {question['generated_content_id']}\n"
        data_for_analysis += f"Question: {question['question']}\n\n"

    # The duplicate detection prompt (updated to clarify only question text is provided)
    duplicate_prompt = """# Duplicate Question Detection Prompt

## Task
You are a data analyst tasked with identifying duplicate questions in a 4th-grade mathematics question database. Your goal is to find semantically unique questions and provide a clean list with their corresponding generated content IDs.

## Instructions

### 1. Data Processing
- You will receive a list of records, each containing a `question` field (plain text) and a `generated_content_id`
- Focus ONLY on the `question` field
- Ignore all other possible fields

### 2. Duplicate Detection Criteria
Identify questions as duplicates if they are:
- **Identical text**: Exact word-for-word matches
- **Semantically equivalent**: Same mathematical concept with minor wording variations
- **Structurally similar**: Same question type with only cosmetic differences

### Examples of duplicates to catch:
- "How many lines of symmetry does the triangle have?" vs "How many lines of symmetry does this triangle have?"
- "What is 5 + 3?" vs "What is 5 plus 3?"
- "Find the area of the rectangle" vs "Calculate the area of the rectangle"

### 3. Output Format
Provide your results in this exact format:

```
UNIQUE QUESTIONS FOUND: [total count]

QUESTION 1:
Generated Content ID: [id]
Question: [question text]

QUESTION 2:
Generated Content ID: [id]
Question: [question text]

[Continue for all unique questions...]

DUPLICATES REMOVED: [count of duplicates found]
```

### 4. Guidelines
- **Case insensitive**: Treat "Triangle" and "triangle" as the same
- **Punctuation flexible**: Ignore minor punctuation differences
- **Whitespace tolerant**: Ignore extra spaces or formatting
- **Mathematical equivalence**: Recognize "5+3" and "5 + 3" as identical
- **Keep the first occurrence**: When duplicates are found, retain the first one encountered
- **Be thorough**: Look for subtle variations that mean the same thing

### 5. Quality Checks
Before finalizing your output:
- Verify each question in your final list is truly unique
- Double-check that you haven't missed any semantic duplicates
- Ensure all generated content IDs are correctly matched to their questions
- Confirm your total counts are accurate

## Data Input Format
Each record will be provided as:
```
Generated Content ID: [id]
Question: [question text]
```

## Important Notes
- Focus solely on mathematical question content for comparison
- Ignore any references to images, diagrams, or external content in similarity assessment
- Mathematical expressions should be treated consistently regardless of formatting
- If uncertain about whether two questions are duplicates, err on the side of keeping them as separate (false negative is better than false positive)

Begin analysis when the database records are provided.

## Database Records to Analyze:
""" + data_for_analysis

    # Initialize OpenAI client with explicit configuration to avoid proxy issues
    import httpx
    client = openai.OpenAI(
        api_key=os.getenv("OPENAI_API_KEY"),
        base_url="https://api.openai.com/v1",
        http_client=httpx.Client(
            timeout=httpx.Timeout(30.0),
            limits=httpx.Limits(max_keepalive_connections=5, max_connections=10)
        )
    )

    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "You are a data analyst specializing in duplicate detection for educational content. Follow the instructions exactly and provide results in the specified format."},
                {"role": "user", "content": duplicate_prompt}
            ]
        )
        result_text = response.choices[0].message.content
        
        # Parse the result to extract unique and duplicate IDs
        unique_ids = []
        duplicate_ids = []
        
        # Extract unique IDs
        unique_pattern = r'Generated Content ID: ([a-f0-9\-]+)'
        unique_matches = re.findall(unique_pattern, result_text)
        unique_ids = unique_matches
        
        # Calculate duplicate IDs (all IDs minus unique IDs)
        all_ids = [q['generated_content_id'] for q in questions_data]
        duplicate_ids = [id for id in all_ids if id not in unique_ids]
        
        # Extract counts from the text
        unique_count_match = re.search(r'UNIQUE QUESTIONS FOUND: (\d+)', result_text)
        duplicate_count_match = re.search(r'DUPLICATES REMOVED: (\d+)', result_text)
        
        unique_count = int(unique_count_match.group(1)) if unique_count_match else len(unique_ids)
        duplicate_count = int(duplicate_count_match.group(1)) if duplicate_count_match else len(duplicate_ids)
        
        return {
            "analysis_text": result_text,
            "unique_ids": unique_ids,
            "duplicate_ids": duplicate_ids,
            "unique_count": unique_count,
            "duplicate_count": duplicate_count,
            "total_count": len(questions_data)
        }
    except Exception as e:
        return {
            "error": f"Failed to analyze duplicates: {str(e)}"
        }

# --- Caching for DB fetches ---
@st.cache_data(show_spinner=True)
def get_questions(standard_id, question_type):
    return fetch_all_questions(standard_id, question_type)

@st.cache_data(show_spinner=True)
def get_difficulty_stats(standard_id, question_type):
    return fetch_difficulty_stats(standard_id, question_type)

@st.cache_data(show_spinner=True)
def get_standard_attributes(standard_id):
    return fetch_standard_attributes(standard_id)

@st.cache_data(show_spinner=True)
def get_external_ids(question_type, grade=None):
    return fetch_external_ids_by_question_type(question_type, grade)

@st.cache_data(show_spinner=True)
def get_question_difficulties(standard_id, question_type):
    return fetch_question_difficulties(standard_id, question_type)

@st.cache_data(show_spinner=True)
def get_questions_by_ids(ids):
    return fetch_questions_by_ids(ids)

@st.cache_data(show_spinner=True)
def get_question_type(question_id):
    return get_question_type_for_id(question_id)

@st.cache_data(show_spinner=True)
def get_difficulties_by_ids(ids):
    return fetch_difficulties_by_question_ids(ids)

@st.cache_data(show_spinner=True)
def get_difficulty_table_summary(question_type, standard_ids):
    return fetch_difficulty_table_summary(question_type, standard_ids)

@st.cache_data(show_spinner=True)
def get_standard_details_by_external_id(external_id):
    return fetch_standard_details_by_external_id(external_id)

@st.cache_data(show_spinner=True)
def get_question_status_by_ids(question_ids):
    return fetch_question_status_by_ids(question_ids)

@st.cache_data(show_spinner=True)
def activate_questions(ids):
    return activate_questions_by_ids(ids)

@st.cache_data(show_spinner=True)
def get_langfuse_prompts():
    return fetch_langfuse_prompts()

@st.cache_data(show_spinner=True)
def get_questions_by_standard_name_and_type(standard_external_id, question_type):
    return fetch_questions_by_standard_name_and_type(standard_external_id, question_type)

@st.cache_data(show_spinner=True)
def get_question_content_by_id(question_id):
    return fetch_question_content_by_id(question_id)

@st.cache_data(show_spinner=True)
def update_question_content(question_id, new_content):
    return update_question_content_by_id(question_id, new_content)

@st.cache_data(show_spinner=True)
def get_standard_attributes_by_type(standard_external_id, type_id):
    return fetch_standard_attributes_by_type(standard_external_id, type_id)

@st.cache_data(show_spinner=True)
def update_standard_attribute_value_cached(attribute_external_id, new_value):
    return update_standard_attribute_value(attribute_external_id, new_value)

@st.cache_data(show_spinner=True)
def update_standard_attribute_properties_cached(attribute_external_id, new_properties):
    return update_standard_attribute_properties(attribute_external_id, new_properties)

@st.cache_data(show_spinner=True)
def get_questions_by_standard_and_config(standard_external_id, config_id):
    return fetch_questions_by_standard_and_config(standard_external_id, config_id)

@st.cache_data(show_spinner=True)
def get_questions_by_ids_direct(question_ids):
    return fetch_questions_by_ids_direct(question_ids)

@st.cache_data(show_spinner=True)
def get_target_data(standard_external_id, content_type_id):
    return fetch_target_data(standard_external_id, content_type_id)

@st.cache_data(show_spinner=True)
def get_lo_based_data(standard_external_id):
    return fetch_lo_based_data(standard_external_id)

@st.cache_data(show_spinner=True)
def get_inactive_lo_data(standard_external_id):
    return fetch_inactive_lo_data(standard_external_id)

# --- Session state initialization ---
for key, default in [
    ('questions', None),
    ('stats', None),
    ('attributes', None),
    ('show_validation', False),
    ('validation_status', {}),
    ('current_question_id', None),
    ('show_summary', False),
    ('selected_options', []),
    ('show_result', False),
    ('show_solution', False),
    ('fail_reasons', {}),  # {question_id: {'reasons': [...], 'other_text': ''}}
    ('selected_question_type', None),
    ('selected_external_id', None),
    ('selected_grade', None),
    ('show_analysis', False),
    ('analysis_result', None),
    ('selected_prompt', None),
    ('direct_ids', []),  # List of IDs entered directly
    ('is_direct_mode', False),  # Flag to indicate if we're in direct ID mode
    ('difficulties', {}),  # Dictionary to store question difficulties
    ('show_standard_details', False),  # Flag to show standard details page
    ('standard_details_data', None),  # Store standard details data
    ('searched_external_id', None),  # Store the searched external_id
    ('show_gap_analysis', False),  # Flag to show gap analysis page
    ('gap_analysis_standard', ''),  # Store the standard for gap analysis
    ('gap_analysis_result', None),  # Store the gap analysis result
    ('gap_analysis_issue', None),  # Store the selected issue for gap analysis
    ('show_placeholder_override', False),  # Flag to show placeholder override page
    ('placeholder_override_type', None),  # Store the selected type (NSB/SB)
    ('placeholder_override_action', None),  # Store the selected action (Set/Remove)
    ('placeholder_override_category', None),  # Store the selected category (Multiselect/MCQ)
    ('placeholder_override_subtype', None),  # Store the selected subtype (NSB/SB)
    ('show_bulk_analysis', False),  # Flag to show bulk analysis page
    ('bulk_analysis_standards', ''),  # Store the standards list for bulk analysis
    ('bulk_analysis_results', None),  # Store the bulk analysis results
    ('regenerate_standard', ''),  # Store the standard to regenerate
    ('bulk_analysis_input', ''),  # Store the bulk analysis text input
    ('show_deactivate_page', False),  # Flag to show deactivate page
    ('deactivate_ids_input', ''),  # Store the deactivate IDs input
    ('deactivate_result', None),  # Store the deactivation result
    ('show_view_errors_page', False),  # Flag to show view errors page
    ('view_errors_ids_input', ''),  # Store the view errors IDs input
    ('view_errors_question_status', None),  # Store the question status data
    ('view_errors_selected_ids', []),  # Store the selected IDs for deactivation
    ('show_prompts_page', False),  # Flag to show prompts page
    ('langfuse_prompts', []),  # Store the fetched prompts from Langfuse
    ('prompt_search_query', ''),  # Store the search query for prompts
    ('selected_prompt_data', None),  # Store the selected prompt data
    ('show_lo_based_page', False),  # Flag to show LO Based page
    ('lo_based_standard_id', ''),  # Store the standard ID for LO Based
    ('lo_based_results', None),  # Store the LO Based results
    ('show_inactive_lo', False),  # Flag to show inactive LOs
    ('inactive_lo_results', None),  # Store the inactive LO results
    ('show_edit_question_page', False),  # Flag to show edit question page
    ('edit_question_ids_input', ''),  # Store the edit question IDs input
    ('edit_question_ids_list', []),  # Store the parsed question IDs list
    ('edit_question_selected_id', None),  # Store the selected question ID for editing
    ('edit_question_content', None),  # Store the current question content
    ('edit_question_edited_content', ''),  # Store the edited content
    ('edit_question_update_status', None),  # Store the update status message
    ('show_edit_lo_page', False),  # Flag to show edit LO page
    ('edit_lo_standard_name', ''),  # Store the standard name for edit LO
    ('edit_lo_selected_type', None),  # Store the selected attribute type
    ('edit_lo_attributes_data', None),  # Store the fetched attributes data
    ('edit_lo_edited_data', {}),  # Store the edited data for each attribute
    ('edit_lo_update_status', None),  # Store the update status message
    ('show_custom_prompt_page', False),  # Flag to show custom prompt page
    ('custom_prompt_standard_name', ''),  # Store the standard name for custom prompt
    ('custom_prompt_config_id', '53fc3de4-277e-11f0-85fd-0eb28d3c3f3f'),  # Store the config ID for custom prompt
    ('custom_prompt_question_ids_input', ''),  # Store the question IDs input
    ('custom_prompt_input_mode', 'standard'),  # Store the input mode (standard or question_ids)
    ('custom_prompt_questions_data', None),  # Store the fetched questions data
    ('custom_prompt_text', ''),  # Store the custom prompt text
    ('custom_prompt_results', None),  # Store the prompt results
    ('custom_prompt_identified_ids', []),  # Store the identified question IDs
    ('custom_prompt_saved_prompts', {}),  # Store saved prompts
    ('custom_prompt_selected_saved', None),  # Store selected saved prompt
    ('show_target_page', False),  # Flag to show target page
    ('target_standard_name', ''),  # Store the standard name for target
    ('target_content_type_id', ''),  # Store the content type ID for target
    ('target_data', None),  # Store the fetched target data
    ('target_update_status', None),  # Store the update status message
    ('target_edited_data', {}),  # Store the edited data for target fields
    ('show_quotes_page', False),  # Flag to show Quotes page
    ('quotes_ids_input', ''),     # Store the Quotes input
    ('quotes_output', ''),        # Store the Quotes output
    ('quotes_show_equivalence', False),  # Flag to show equivalence SQL
]:
    if key not in st.session_state:
        st.session_state[key] = default

FAILURE_OPTIONS = [
    "Formatting",
    "Cognitive Load",
    "Broken Question",
    "Out of Scope",
    "Change Difficulty",
    "Prompt Issue",
    "Others"
]

QUESTION_TYPES = [
    "Multi Select Question",
    "MCQ",
    "Text Entry Question",
    "Drag and Drop Question"
]

# --- Main Page ---
if not st.session_state.show_validation and not st.session_state.show_standard_details and not st.session_state.show_gap_analysis and not st.session_state.show_placeholder_override and not st.session_state.show_bulk_analysis and not st.session_state.show_deactivate_page and not st.session_state.show_view_errors_page and not st.session_state.show_prompts_page and not st.session_state.show_lo_based_page and not st.session_state.show_edit_question_page and not st.session_state.show_edit_lo_page and not st.session_state.show_custom_prompt_page and not st.session_state.show_target_page and not st.session_state.get('show_viewqs_page', False) and not st.session_state.get('show_quotes_page', False):
    st.title("🧠 Question Validator Dashboard")
    
    # Clear Cache, Gap Analysis, Placeholder Override, Deactivate, ViewErrors, Prompts, LO Based, EditQuestion, Edit_LO, and CustomPrompt Buttons
    col1, col2, col3, col4, col5, col6, col7, col8, col9, col10 = st.columns(10)
    with col1:
        if st.button("🗑️ Clear Cache", key="clear_cache_btn", type="secondary", use_container_width=True):
            st.cache_data.clear()
            st.success("Cache cleared successfully! All data will be freshly fetched on next request.")
            st.rerun()
    with col2:
        if st.button("🔍 Gap Analysis", key="gap_analysis_btn", type="secondary", use_container_width=True):
            st.session_state.show_gap_analysis = True
            st.session_state.gap_analysis_standard = ''
            st.session_state.gap_analysis_result = None
            st.session_state.gap_analysis_issue = None
            st.rerun()
    with col3:
        if st.button("🚫 Deactivate", key="deactivate_btn", type="secondary", use_container_width=True):
            st.session_state.show_deactivate_page = True
            st.session_state.deactivate_ids_input = ''
            st.session_state.deactivate_result = None
            st.rerun()
    with col4:
        if st.button("👁️ ViewErrors", key="view_errors_btn", type="secondary", use_container_width=True):
            st.session_state.show_view_errors_page = True
            st.session_state.view_errors_ids_input = ''
            st.session_state.view_errors_question_status = None
            st.session_state.view_errors_selected_ids = []
            st.session_state.view_errors_action_message = ''
            st.rerun()
    with col5:
        if st.button("🎯 Target", key="target_btn", type="secondary", use_container_width=True):
            st.session_state.show_target_page = True
            st.session_state.target_standard_name = ''
            st.session_state.target_content_type_id = ''
            st.session_state.target_data = None
            st.session_state.target_update_status = None
            st.session_state.target_edited_data = {}
            st.rerun()
    with col6:
        if st.button("📊 LO Based", key="lo_based_btn", type="secondary", use_container_width=True):
            st.session_state.show_lo_based_page = True
            st.session_state.lo_based_standard_id = ''
            st.session_state.lo_based_results = None
            st.rerun()
    with col7:
        if st.button("✏️ EditQuestion", key="edit_question_btn", type="secondary", use_container_width=True):
            st.session_state.show_edit_question_page = True
            st.session_state.edit_question_ids_input = ''
            st.session_state.edit_question_ids_list = []
            st.session_state.edit_question_selected_id = None
            st.session_state.edit_question_content = None
            st.session_state.edit_question_edited_content = ''
            st.session_state.edit_question_update_status = None
            st.rerun()
    with col8:
        if st.button("📝 Edit_LO", key="edit_lo_btn", type="secondary", use_container_width=True):
            st.session_state.show_edit_lo_page = True
            st.session_state.edit_lo_standard_name = ''
            st.session_state.edit_lo_selected_type = None
            st.session_state.edit_lo_attributes_data = None
            st.session_state.edit_lo_edited_data = {}
            st.session_state.edit_lo_update_status = None
            st.rerun()
    with col9:
        if st.button("🤖 CustomPrompt", key="custom_prompt_btn", type="secondary", use_container_width=True):
            st.session_state.show_custom_prompt_page = True
            st.session_state.custom_prompt_standard_name = ''
            st.session_state.custom_prompt_config_id = '53fc3de4-277e-11f0-85fd-0eb28d3c3f3f'
            st.session_state.custom_prompt_question_ids_input = ''
            st.session_state.custom_prompt_input_mode = 'standard'
            st.session_state.custom_prompt_questions_data = None
            st.session_state.custom_prompt_text = ''
            st.session_state.custom_prompt_results = None
            st.session_state.custom_prompt_identified_ids = []
            st.session_state.custom_prompt_selected_saved = None
            st.rerun()
    with col10:
        if st.button("💬 Quotes", key="quotes_btn", type="secondary", use_container_width=True):
            # Clear all session state and route to Quotes page
            for key in list(st.session_state.keys()):
                if key.startswith('show_') or key.endswith('_input') or key.endswith('_result') or key.endswith('_data') or key.endswith('_ids') or key.endswith('_selected') or key.endswith('_status') or key.endswith('_summary') or key.endswith('_questions') or key.endswith('_prompt'):
                    st.session_state[key] = False if key.startswith('show_') else ''
            st.session_state.show_quotes_page = True
            st.session_state.quotes_ids_input = ''
            st.session_state.quotes_output = ''
            st.rerun()
    
    # Standard Search Section
    st.subheader("🔍 Search Standard by External ID")
    col1, col2, col3 = st.columns([4, 1, 1])
    with col1:
        external_id_input = st.text_input(
            "Standard External ID",
            placeholder="e.g., CCSS.MATH.CONTENT.4.MD.B.4+2",
            key="external_id_search"
        )
    with col2:
        st.write("")  # Add some spacing to align with text input
        if st.button("Search Standard", key="search_standard_btn", use_container_width=True):
            if external_id_input:
                try:
                    # Fetch standard details
                    standard_details = get_standard_details_by_external_id(external_id_input)
                    if standard_details:
                        st.session_state.standard_details_data = standard_details
                        st.session_state.searched_external_id = external_id_input
                        st.session_state.show_standard_details = True
                        st.rerun()
                    else:
                        st.error("No standard found with the provided external ID")
                except Exception as e:
                    st.error(f"Error fetching standard details: {str(e)}")
            else:
                st.error("Please enter a standard external ID")
    with col3:
        st.write("")
        if st.button("ViewQs", key="viewqs_btn", use_container_width=True):
            if external_id_input:
                # Clear all other session state and route to ViewQs page
                for key in [
                    'show_validation', 'validation_status', 'fail_reasons', 'show_summary',
                    'current_question_id', 'selected_options', 'show_result', 'show_solution',
                    'show_fail_reasons', 'difficulties', 'direct_ids', 'is_direct_mode', 'analysis_result', 'selected_prompt',
                    'end_review', 'show_deactivate_confirm', 'deactivation_done', 'deactivation_count',
                    'show_standard_details', 'standard_details_data', 'searched_external_id',
                    'show_gap_analysis', 'gap_analysis_standard', 'gap_analysis_result', 'gap_analysis_issue',
                    'show_placeholder_override', 'placeholder_override_type', 'placeholder_override_action',
                    'placeholder_override_category', 'placeholder_override_subtype',
                    'show_bulk_analysis', 'bulk_analysis_standards', 'bulk_analysis_results', 'regenerate_standard',
                    'bulk_analysis_input', 'show_deactivate_page', 'deactivate_ids_input', 'deactivate_result',
                    'show_view_errors_page', 'view_errors_ids_input', 'view_errors_question_status', 'view_errors_selected_ids',
                    'show_prompts_page', 'langfuse_prompts', 'prompt_search_query', 'selected_prompt_data',
                    'show_lo_based_page', 'lo_based_standard_id', 'lo_based_results', 'show_inactive_lo', 'inactive_lo_results',
                    'show_edit_question_page', 'edit_question_ids_input', 'edit_question_ids_list', 'edit_question_selected_id', 'edit_question_content', 'edit_question_edited_content', 'edit_question_update_status',
                    'show_edit_lo_page', 'edit_lo_standard_name', 'edit_lo_selected_type', 'edit_lo_attributes_data', 'edit_lo_edited_data', 'edit_lo_update_status',
                    'show_custom_prompt_page', 'custom_prompt_standard_name', 'custom_prompt_config_id', 'custom_prompt_question_ids_input', 'custom_prompt_input_mode', 'custom_prompt_questions_data', 'custom_prompt_text', 'custom_prompt_results', 'custom_prompt_identified_ids', 'custom_prompt_saved_prompts', 'custom_prompt_selected_saved',
                    'show_target_page', 'target_standard_name', 'target_content_type_id', 'target_data', 'target_update_status', 'target_edited_data',
                    'show_quotes_page', 'quotes_ids_input', 'quotes_output'
                ]:
                    if key in st.session_state:
                        del st.session_state[key]
                st.session_state.searched_external_id = external_id_input
                st.session_state.show_viewqs_page = True
                st.rerun()
            else:
                st.error("Please enter a standard external ID")
    
    st.markdown("---")

    # Direct ID Input Section
    st.subheader("🔍 View Questions by ID")
    st.markdown("Enter one or more question IDs (one per line):")
    ids_input = st.text_area(
        "Question IDs",
        placeholder="Enter IDs here...\nExample:\n6c174bd4-b498-4b77-8c14-c6df995d1e5a\ndbbec73e-db8c-4d49-9c93-dd7d87c83ad5",
        height=100
    )
    
    if st.button("View Questions", key="view_direct_ids"):
        if ids_input:
            # Parse IDs from input
            ids = [id.strip() for id in ids_input.split('\n') if id.strip()]
            if ids:
                try:
                    # Fetch questions
                    questions = get_questions_by_ids(ids)
                    if questions and len(questions) > 0:
                        st.session_state.questions = questions
                        st.session_state.direct_ids = ids
                        st.session_state.is_direct_mode = True
                        
                        # Get standard ID from first question
                        standard_id = questions[0]['standard_id']
                        
                        # Get question type
                        question_type = get_question_type(questions[0]['id'])
                        if question_type:
                            st.session_state.selected_question_type = question_type
                            
                            # Fetch additional data
                            stats = get_difficulty_stats(standard_id, question_type)
                            attributes = get_standard_attributes(standard_id)
                            st.session_state.stats = stats
                            st.session_state.attributes = attributes
                            
                            # Fetch difficulties for all input question IDs (direct mode)
                            st.session_state.difficulties = get_difficulties_by_ids(ids)
                            
                            # Go to validation page
                            st.session_state.show_validation = True
                            st.session_state.current_question_id = questions[0]['id']
                            st.rerun()
                        else:
                            st.error("Could not determine question type")
                    else:
                        st.error("No questions found with the provided IDs")
                except Exception as e:
                    st.error(f"Error fetching questions: {str(e)}")
            else:
                st.error("Please enter at least one question ID")
        else:
            st.error("Please enter question IDs")

    st.markdown("---")
    st.subheader("📚 Browse by Question Type")
    
    # Question Type Selection
    st.subheader("Select Question Type")
    cols = st.columns(4)
    for idx, q_type in enumerate(QUESTION_TYPES):
        with cols[idx]:
            if st.button(q_type, use_container_width=True):
                st.session_state.selected_question_type = q_type
                st.session_state.selected_external_id = None
                st.session_state.selected_grade = None
                st.session_state.is_direct_mode = False
                st.rerun()

    # Show External IDs if question type is selected
    if st.session_state.selected_question_type:
        st.markdown("---")
        st.subheader(f"Available Standards for {st.session_state.selected_question_type}")
        
        # Grade Selection
        st.markdown("**📚 Select Grade:**")
        grades = [3, 4, 5, 6, 7, 8]
        grade_cols = st.columns(6)
        
        selected_grade = None
        for idx, grade in enumerate(grades):
            with grade_cols[idx]:
                if st.button(f"{grade}-Grade", key=f"grade_{grade}_btn", use_container_width=True):
                    selected_grade = grade
                    st.session_state.selected_grade = grade
                    st.rerun()
        
        # Show selected grade if one is chosen
        if hasattr(st.session_state, 'selected_grade') and st.session_state.selected_grade:
            st.info(f"**Selected Grade:** {st.session_state.selected_grade}-Grade")
        
        # Direct Standard ID Search
        st.markdown("**🔍 Direct Standard Search**")
        col1, col2 = st.columns([4, 1])
        with col1:
            direct_standard_input = st.text_input(
                "Enter Standard Name (External ID)",
                placeholder="e.g., CCSS.MATH.CONTENT.6.SP.B.5.C+3",
                key="direct_standard_search"
            )
        with col2:
            st.write("")  # Add some spacing to align with text input
            if st.button("Search Standard", key="direct_standard_search_btn", use_container_width=True):
                if direct_standard_input:
                    try:
                        # Search by external ID (standard name)
                        standard_details = get_standard_details_by_external_id(direct_standard_input)
                        if standard_details:
                            # Get the standard ID from the first result
                            standard_id = standard_details[0]['standard_id']
                            st.session_state.selected_external_id = standard_id
                            st.rerun()
                        else:
                            st.error("No standard found with the provided name")
                    except Exception as e:
                        st.error(f"Error searching for standard: {str(e)}")
                else:
                    st.error("Please enter a Standard Name")
        
        st.markdown("---")
        st.markdown("**📋 Or select from available standards:**")
        
        # Only show standards if a grade is selected
        if hasattr(st.session_state, 'selected_grade') and st.session_state.selected_grade:
            external_ids = get_external_ids(st.session_state.selected_question_type, st.session_state.selected_grade)
        else:
            external_ids = []
            st.info("Please select a grade above to view available standards.")
        
        if external_ids:
            # Table Summary Button
            standard_ids = [row['standard_id'] for row in external_ids]
            if 'show_table_summary' not in st.session_state:
                st.session_state.show_table_summary = False
            if st.button("Table Summary", key="table_summary_btn"):
                st.session_state.show_table_summary = True
            if st.session_state.show_table_summary:
                with st.spinner("Fetching summary table..."):
                    summary_rows = get_difficulty_table_summary(st.session_state.selected_question_type, standard_ids)
                if summary_rows:
                    st.dataframe(summary_rows, hide_index=True)
                else:
                    st.info("No summary data found for these standards.")
                if st.button("Close Table Summary", key="close_table_summary_btn"):
                    st.session_state.show_table_summary = False
            # Create a grid of buttons for external IDs
            num_cols = 3
            cols = st.columns(num_cols)
            
            for idx, ext_id in enumerate(external_ids):
                col_idx = idx % num_cols
                with cols[col_idx]:
                    if st.button(
                        ext_id['external_id'],
                        key=f"ext_id_{idx}",
                        use_container_width=True
                    ):
                        st.session_state.selected_external_id = ext_id['standard_id']
                        st.rerun()
        else:
            st.warning("No standards found for this question type")

    # Show data if external ID is selected
    if st.session_state.selected_external_id:
        standard_id = st.session_state.selected_external_id
        
        # Fetch and cache data
        questions = get_questions(
            standard_id,
            st.session_state.selected_question_type
        )
        stats = get_difficulty_stats(standard_id, st.session_state.selected_question_type)
        attributes = get_standard_attributes(standard_id)
        st.session_state.questions = questions
        st.session_state.stats = stats
        st.session_state.attributes = attributes
        # Fetch difficulties for standard flow
        st.session_state.difficulties = get_question_difficulties(standard_id, st.session_state.selected_question_type)

        # Top row: Questions Overview and Difficulty Statistics
        col1, col2 = st.columns(2)
        with col1:
            st.subheader("📊 Questions Overview")
            st.metric(
                "Total Questions Fetched",
                len(questions),
                help="Total number of questions available for validation"
            )
            if questions:
                st.write("Preview of Questions:")
                for q in questions[:3]:
                    content = json.loads(q["content"])
                    st.markdown(f"- {content.get('question')[:100]}...")
            else:
                st.warning("No questions found for this standard ID")
        with col2:
            st.subheader("📈 Difficulty Statistics")
            if stats:
                st.dataframe(
                    stats,
                    column_config={
                        "standard_id": "Standard ID",
                        "standards_external_id": "Standard Name",
                        "Easy": "Easy Questions",
                        "Medium": "Medium Questions",
                        "Hard": "Hard Questions"
                    },
                    hide_index=True
                )
            else:
                st.warning("No statistics found for this standard ID")

        # Bottom row: Standard Attributes and Validation Button
        st.markdown("---")
        col3, col4 = st.columns([3, 1])
        with col3:
            st.subheader("📋 Standard Attributes")
            if attributes:
                st.write("Learning Objectives:")
                learning_objectives = [attr for attr in attributes if attr['attribute_type'] == 'LearningObjective']
                for obj in learning_objectives:
                    st.markdown(f"- {obj['attribute_value']}")
                other_attributes = [attr for attr in attributes if attr['attribute_type'] != 'LearningObjective']
                if other_attributes:
                    st.write("Other Attributes:")
                    for attr in other_attributes:
                        with st.expander(f"{attr['attribute_type']}"):
                            st.markdown(f"**Value:** {attr['attribute_value']}")
                            if attr['attribute_properties']:
                                st.markdown("**Properties:**")
                                st.json(attr['attribute_properties'])
            else:
                st.warning("No attributes found for this standard ID")
        with col4:
            st.subheader("Validation")
            if questions and stats:
                if st.button("Start Question Validation", type="primary", use_container_width=True):
                    # Fetch difficulties right before entering validation mode
                    st.session_state.difficulties = get_question_difficulties(standard_id, st.session_state.selected_question_type)
                    # Clear all UI except validation
                    st.session_state.show_validation = True
                    st.session_state.current_question_id = None
                    st.session_state.selected_options = []
                    st.session_state.show_result = False
                    st.session_state.show_summary = False
                    st.rerun()
                if st.button("Check Duplicates", use_container_width=True):
                    # Read the prompt file
                    prompt = read_prompt_file("duplicatevalidator.txt")
                    if prompt:
                        # Run duplicate validation
                        duplicate_results = validate_duplicates(questions, prompt)
                        # Display results
                        st.subheader("Duplicate Check Results")
                        # Count results
                        passed = sum(1 for r in duplicate_results.values() if r.get('passed', False))
                        failed = len(duplicate_results) - passed
                        # Show summary
                        st.metric("Passed", passed)
                        st.metric("Failed", failed)
                        # Show detailed results
                        with st.expander("View Detailed Results"):
                            for question_id, result in duplicate_results.items():
                                # Find the question text for this ID
                                question_text = next((q['question'] for q in st.session_state.processed_questions if q['id'] == question_id), "Question not found")
                                st.markdown(f"**Question ID:** {question_id}")
                                st.markdown(f"**Question:** {question_text}")
                                st.markdown(f"**Status:** {'✅ Passed' if result['passed'] else '❌ Failed'}")
                                st.markdown(f"**Reason:** {result['reason']}")
                                st.markdown("---")
                        # Download button
                        csv = download_duplicate_results(duplicate_results)
                        st.download_button(
                            label="Download Results",
                            data=csv,
                            file_name="duplicate_check_results.csv",
                            mime="text/csv"
                        )
            else:
                st.info("Please wait for data to load...")

# --- Standard Details Page ---
elif st.session_state.show_standard_details:
    st.title("📋 Standard Details")
    
    # Close and Download buttons
    col1, col2 = st.columns([1, 1])
    with col1:
        if st.button("✖ Close", key="close_standard_details"):
            st.session_state.show_standard_details = False
            st.session_state.standard_details_data = None
            st.session_state.searched_external_id = None
            st.rerun()
    with col2:
        if st.session_state.standard_details_data:
            # Generate download file
            download_data = download_standard_details(
                st.session_state.standard_details_data, 
                st.session_state.searched_external_id
            )
            # Create filename
            filename = f"standard_details_{st.session_state.searched_external_id.replace('.', '_').replace('+', '_')}.txt"
            st.download_button(
                label="📥 Download Standard Details",
                data=download_data,
                file_name=filename,
                mime="text/plain",
                key="download_standard_btn"
            )
    
    if st.session_state.standard_details_data:
        data = st.session_state.standard_details_data
        external_id = st.session_state.searched_external_id
        
        # Display standard description (unique)
        if data:
            standard_description = data[0]['standard_description']
            standard_id = data[0]['standard_id']
            st.markdown(f"**Standard External ID:** `{external_id}`")
            st.markdown(f"**Standard ID:** `{standard_id}`")
            st.markdown(f"**Standard Description:** {standard_description}")
            st.markdown("---")
            
            # Group attributes by type
            attributes_by_type = {}
            for item in data:
                attr_type = item['attribute_type']
                if attr_type not in attributes_by_type:
                    attributes_by_type[attr_type] = []
                attributes_by_type[attr_type].append(item)
            
            # Display attributes by type
            for attr_type in ['AssessmentBoundary', 'DifficultyDefinition', 'LearningObjective']:
                if attr_type in attributes_by_type:
                    st.subheader(f"📝 {attr_type}")
                    for item in attributes_by_type[attr_type]:
                        st.markdown(f"**{item['attribute_value']}**")
                        if item['attribute_properties']:
                            with st.expander("Properties"):
                                st.json(item['attribute_properties'])
                        st.markdown("---")
            
            # Display any other attribute types
            for attr_type, items in attributes_by_type.items():
                if attr_type not in ['AssessmentBoundary', 'DifficultyDefinition', 'LearningObjective']:
                    st.subheader(f"📝 {attr_type}")
                    for item in items:
                        st.markdown(f"**{item['attribute_value']}**")
                        if item['attribute_properties']:
                            with st.expander("Properties"):
                                st.json(item['attribute_properties'])
                        st.markdown("---")

# --- Validation Page ---
elif st.session_state.show_validation and not st.session_state.show_analysis:
    st.title("Validate Question")
    questions = st.session_state.questions or []
    validation_status = st.session_state.validation_status or {}
    
    # Get list of unreviewed questions
    if st.session_state.is_direct_mode:
        # In direct mode, only show the specified questions
        unreviewed = [q for q in questions if q['id'] in st.session_state.direct_ids and q['id'] not in validation_status]
        reviewed = [q for q in questions if q['id'] in st.session_state.direct_ids and q['id'] in validation_status]
    else:
        # Normal mode - show all questions
        unreviewed = [q for q in questions if q['id'] not in validation_status]
        reviewed = [q for q in questions if q['id'] in validation_status]
    # Pick a random question if needed
    if not st.session_state.current_question_id or st.session_state.current_question_id not in [q['id'] for q in questions]:
        if unreviewed:
            st.session_state.current_question_id = random.choice(unreviewed)['id']
        else:
            st.session_state.current_question_id = None
    
    # Get the current question
    current_q = next((q for q in questions if q['id'] == st.session_state.current_question_id), None)
    # Layout: Question left, summary right
    qcol, scol = st.columns([2, 1])
    with qcol:
        # Home button
        if st.button("🏠 Home", key="home_btn"):
            # Reset all relevant session state variables
            for key in [
                'show_validation', 'validation_status', 'fail_reasons', 'show_summary',
                'current_question_id', 'selected_options', 'show_result', 'show_solution',
                'show_fail_reasons', 'difficulties', 'direct_ids', 'is_direct_mode', 'analysis_result', 'selected_prompt',
                'end_review', 'show_deactivate_confirm', 'deactivation_done', 'deactivation_count']:
                if key in st.session_state:
                    del st.session_state[key]
            st.rerun()
        if current_q:
            content = json.loads(current_q['content'])
            st.subheader("Question Validation")
            
            # Display question ID and difficulty
            difficulty = st.session_state.difficulties.get(current_q['id'], 'Unknown')
            difficulty_color = {
                'easy': 'green',
                'medium': 'orange',
                'hard': 'red'
            }.get(difficulty.lower(), 'gray')
            
            st.markdown(f"**Question ID:** `{current_q['id']}` [View in Athena](https://app.athena.learnwith.ai/quiz-preview?contentId={current_q['id']})")
            st.markdown(f"**Difficulty:** <span style='color:{difficulty_color}; font-weight:bold;'>{difficulty.upper()}</span>", unsafe_allow_html=True)
            
            # Athena iframe for question preview
            st.markdown("---")
            st.markdown("**Question Preview:**")
            athena_url = f"https://app.athena.learnwith.ai/quiz-preview?contentId={current_q['id']}"
            
            # Create iframe with Athena preview (increased size)
            iframe_html = f"""
            <iframe 
                src="{athena_url}" 
                width="100%" 
                height="800" 
                frameborder="0"
                style="border: 1px solid #ddd; border-radius: 5px;"
                allowfullscreen>
            </iframe>
            """
            st.markdown(iframe_html, unsafe_allow_html=True)
            
            # Step-by-step solution modal
            if 'worked_example' in content:
                if st.button("Show Step-by-step Solution", key=f"soln_{current_q['id']}"):
                    st.session_state.show_solution = True
                if st.session_state.get('show_solution', False):
                    with st.container(border=True):
                        st.markdown("<h4>Step-by-step solution <span style='float:right; cursor:pointer; color:#888;' onclick=\"window.location.reload()\">✖</span></h4>", unsafe_allow_html=True)
                        steps = content['worked_example']
                        # Handle dict with steps
                        if isinstance(steps, dict) and 'steps' in steps:
                            for step in steps['steps']:
                                order = step.get('order', '')
                                text = step.get('step', '')
                                st.markdown(f"<div style='margin-bottom:8px;'><span style='display:inline-block;background:#2563eb;color:white;border-radius:50%;width:28px;height:28px;line-height:28px;text-align:center;font-weight:bold;margin-right:10px;'>{order}</span> {text}</div>", unsafe_allow_html=True)
                        elif isinstance(steps, str):
                            steps = [s.strip() for s in steps.split('\n') if s.strip()]
                            for idx, step in enumerate(steps, 1):
                                st.markdown(f"<div style='margin-bottom:8px;'><span style='display:inline-block;background:#2563eb;color:white;border-radius:50%;width:28px;height:28px;line-height:28px;text-align:center;font-weight:bold;margin-right:10px;'>{idx}</span> {step}</div>", unsafe_allow_html=True)
                        elif isinstance(steps, list):
                            for idx, step in enumerate(steps, 1):
                                st.markdown(f"<div style='margin-bottom:8px;'><span style='display:inline-block;background:#2563eb;color:white;border-radius:50%;width:28px;height:28px;line-height:28px;text-align:center;font-weight:bold;margin-right:10px;'>{idx}</span> {step}</div>", unsafe_allow_html=True)
                        st.button("Close", key="close_soln", on_click=lambda: st.session_state.update({'show_solution': False}))
            
            # Pass/Fail buttons
            colA, colB = st.columns(2)
            with colA:
                if st.button("✅ Pass", key=f"pass_{current_q['id']}"):
                    st.session_state.validation_status[current_q['id']] = 'pass'
                    st.session_state.current_question_id = None
                    st.session_state.selected_options = []
                    st.session_state.show_result = False
                    st.session_state.show_solution = False
                    # Remove any previous fail reasons if marked as pass
                    if current_q['id'] in st.session_state.fail_reasons:
                        del st.session_state.fail_reasons[current_q['id']]
                    st.rerun()
            with colB:
                if st.button("❌ Fail", key=f"fail_{current_q['id']}"):
                    st.session_state.show_fail_reasons = current_q['id']
            
            # Show fail reasons if fail was clicked for this question
            if st.session_state.get('show_fail_reasons', None) == current_q['id']:
                st.markdown("**Please select the reason(s) for failure:**")
                selected_reasons = st.session_state.fail_reasons.get(current_q['id'], {}).get('reasons', [])
                new_selected = []
                for opt in FAILURE_OPTIONS:
                    checked = st.checkbox(opt, value=(opt in selected_reasons), key=f"failreason_{current_q['id']}_{opt}")
                    if checked:
                        new_selected.append(opt)
                other_text = st.session_state.fail_reasons.get(current_q['id'], {}).get('other_text', '')
                if "Others" in new_selected:
                    other_text = st.text_area("Please specify other reason:", value=other_text, key=f"failreason_other_{current_q['id']}")
                # Save reasons in session state
                st.session_state.fail_reasons[current_q['id']] = {
                    'reasons': new_selected,
                    'other_text': other_text
                }
                if st.button("Confirm Fail", key=f"confirmfail_{current_q['id']}"):
                    st.session_state.validation_status[current_q['id']] = 'fail'
                    st.session_state.current_question_id = None
                    st.session_state.selected_options = []
                    st.session_state.show_result = False
                    st.session_state.show_solution = False
                    st.session_state.show_fail_reasons = None
                    st.rerun()
            
            # Add Analyze button after the Pass/Fail buttons
            if st.button("🔍 Analyze Question", key=f"analyze_{current_q['id']}"):
                st.session_state.show_analysis = True
                st.session_state.analysis_result = None
                st.session_state.selected_prompt = None
                st.rerun()
            
            # Next button
            if st.button("Next Random Question"):
                if unreviewed:
                    st.session_state.current_question_id = random.choice(unreviewed)['id']
                    st.session_state.selected_options = []
                    st.session_state.show_result = False
                    st.session_state.show_solution = False
                    st.session_state.show_fail_reasons = None
                    st.rerun()
                else:
                    st.success("All questions have been reviewed!")
    
    with scol:
        st.subheader("Live Summary")
        total = len(questions)
        passed = sum(1 for v in validation_status.values() if v == 'pass')
        failed = sum(1 for v in validation_status.values() if v == 'fail')
        pending = max(0, total - passed - failed)
        st.metric("Total", total)
        st.metric("Passed", passed)
        st.metric("Failed", failed)
        st.metric("Pending", pending)
        failed_ids = [qid for qid, status in validation_status.items() if status == 'fail']
        # Download button above failed IDs
        if failed_ids:
            # Prepare failed info with reasons
            failed_lines = []
            for qid in failed_ids:
                reasons = st.session_state.fail_reasons.get(qid, {}).get('reasons', [])
                other_text = st.session_state.fail_reasons.get(qid, {}).get('other_text', '')
                line = f"{qid} | Reasons: {', '.join(reasons)}"
                if other_text:
                    line += f" | Other: {other_text}"
                failed_lines.append(line)
            failed_txt = io.StringIO("\n".join(failed_lines))
            st.download_button("Download Failed IDs (.txt)", data=failed_txt.getvalue(), file_name="failed_questions.txt", mime="text/plain", key="download_failed_ids_main")
            st.markdown("**Failed Question IDs:**")
            for qid in failed_ids:
                st.code(qid)
        # Show summary modal if requested
        if st.button("Show Summary"):
            st.session_state.show_summary = True
            st.rerun()
        if st.session_state.get('show_summary', False):
            st.markdown("---")
            st.subheader("Validation Summary")
            st.write(f"**Total Questions:** {total}")
            st.write(f"**Passed:** {passed}")
            st.write(f"**Failed:** {failed}")
            st.write(f"**Pending:** {pending}")
            if failed_ids:
                st.write("**Failed Question IDs:**")
                for qid in failed_ids:
                    st.code(qid)
                st.download_button("Download Failed IDs (.txt)", data=failed_txt.getvalue(), file_name="failed_questions.txt", mime="text/plain", key="download_failed_ids_summary")
            if st.button("Close Summary"):
                st.session_state.show_summary = False
                st.rerun()
        # End Review and Deactivate Flow
        st.markdown("---")
        if 'end_review' not in st.session_state:
            st.session_state.end_review = False
        if 'show_deactivate_confirm' not in st.session_state:
            st.session_state.show_deactivate_confirm = False
        if st.button("End Review", key="end_review_btn"):
            st.session_state.end_review = True
            st.session_state.show_deactivate_confirm = False
            st.rerun()
        if st.session_state.end_review:
            st.info("You have ended the review. What would you like to do next?")
            colA, colB = st.columns(2)
            with colA:
                if st.button("Deactivate Failed Questions", key="deactivate_failed_btn"):
                    st.session_state.show_deactivate_confirm = True
            with colB:
                if st.button("Go to Home", key="go_home_btn"):
                    # Reset all relevant session state variables
                    for key in [
                        'show_validation', 'validation_status', 'fail_reasons', 'show_summary',
                        'current_question_id', 'selected_options', 'show_result', 'show_solution',
                        'show_fail_reasons', 'difficulties', 'direct_ids', 'is_direct_mode', 'analysis_result', 'selected_prompt',
                        'end_review', 'show_deactivate_confirm', 'deactivation_done', 'deactivation_count']:
                        if key in st.session_state:
                            del st.session_state[key]
                    st.rerun()
            if st.session_state.show_deactivate_confirm:
                st.warning("Are you sure you want to deactivate all failed questions? This action cannot be undone.")
                if st.button("Confirm Deactivation", key="confirm_deactivate_btn"):
                    num_deactivated = deactivate_questions_by_ids(failed_ids)
                    st.session_state.deactivation_done = True
                    st.session_state.deactivation_count = num_deactivated
                    st.session_state.show_deactivate_confirm = False
                    st.rerun()
            if st.session_state.get('deactivation_done', False):
                st.success(f"Deactivated {st.session_state.get('deactivation_count', 0)} failed questions.")
                if st.button("Go to Home", key="go_home_btn_after_deactivate"):
                    for key in [
                        'show_validation', 'validation_status', 'fail_reasons', 'show_summary',
                        'current_question_id', 'selected_options', 'show_result', 'show_solution',
                        'show_fail_reasons', 'difficulties', 'direct_ids', 'is_direct_mode', 'analysis_result', 'selected_prompt',
                        'end_review', 'show_deactivate_confirm', 'deactivation_done', 'deactivation_count']:
                        if key in st.session_state:
                            del st.session_state[key]
                    st.rerun()

# --- Analysis Page ---
elif st.session_state.show_analysis:
    st.title("Analyze Question")
    questions = st.session_state.questions or []
    validation_status = st.session_state.validation_status or {}
    current_q = next((q for q in questions if q['id'] == st.session_state.current_question_id), None)
    # Layout: Question left, analysis right
    qcol, scol = st.columns([2, 1])
    with qcol:
        # Home button
        if st.button("🏠 Home", key="home_btn_analysis"):
            st.session_state.show_analysis = False
            st.session_state.current_question_id = None
            st.session_state.selected_options = []
            st.session_state.show_result = False
            st.rerun()
        if current_q:
            content = json.loads(current_q['content'])
            st.subheader("Question Analysis")
            
            # Display question ID and difficulty
            difficulty = st.session_state.difficulties.get(current_q['id'], 'Unknown')
            difficulty_color = {
                'easy': 'green',
                'medium': 'orange',
                'hard': 'red'
            }.get(difficulty.lower(), 'gray')
            
            st.markdown(f"**Question ID:** `{current_q['id']}`")
            st.markdown(f"**Difficulty:** <span style='color:{difficulty_color}; font-weight:bold;'>{difficulty.upper()}</span>", unsafe_allow_html=True)
            
            # Athena iframe for question preview
            st.markdown("---")
            st.markdown("**Question Preview:**")
            athena_url = f"https://app.athena.learnwith.ai/quiz-preview?contentId={current_q['id']}"
            
            # Create iframe with Athena preview
            iframe_html = f"""
            <iframe 
                src="{athena_url}" 
                width="100%" 
                height="600" 
                frameborder="0"
                style="border: 1px solid #ddd; border-radius: 5px;"
                allowfullscreen>
            </iframe>
            """
            st.markdown(iframe_html, unsafe_allow_html=True)
            
            # Analysis section
            st.markdown("---")
            st.subheader("Question Analysis")
            
            # Get the selected grade for analysis context
            selected_grade = getattr(st.session_state, 'selected_grade', 4)  # Default to grade 4 if not set
            
            if st.button("Run Analysis", key="run_analysis_analysis"):
                with st.spinner("Analyzing question..."):
                    content = json.loads(current_q['content'])
                    question_text = content.get('question', '')
                    
                    # Create a grade-specific prompt for analysis
                    grade_prompt = f"""You are an expert {selected_grade}th-grade math faculty.
I will give you a screenshot or text of a math question designed for Grade {selected_grade} students.
Your task is to evaluate whether the question is suitable for {selected_grade}th graders using the following format strictly:

Grade Appropriateness: ✅ Pass / ❌ Fail
Instruction Clarity: ✅ Pass / ❌ Fail
Difficulty: 🟢 Low / 🟡 Medium / 🔴 High

Explanation:
[4–5 lines explaining whether the logic, operations, or structure are suitable or misleading.]

Verdict: ✅ Pass / ❌ Fail
Do not explain individual answer options.
Only include explanation under the Explanation field.
Keep it concise and objective."""
                    
                    st.session_state.analysis_result = analyze_question(
                        question_text,
                        grade_prompt,
                        st.session_state.attributes or []
                    )
                
                if st.session_state.analysis_result:
                    st.markdown("### Analysis Results")
                    ar = st.session_state.analysis_result
                    if 'error' in ar:
                        st.error(ar['error'])
                    else:
                        st.markdown(f"**Grade Appropriateness:** {ar.get('grade_appropriateness','')}")
                        st.markdown(f"**Instruction Clarity:** {ar.get('instruction_clarity','')}")
                        st.markdown(f"**Difficulty:** {ar.get('difficulty','')}")
                        st.markdown(f"**Explanation:** {ar.get('explanation','')}")
                        st.markdown(f"**Verdict:** {ar.get('verdict','')}")
                        with st.expander("Show Raw LLM Output"):
                            st.code(ar.get('raw_output',''))
                
                col1, col2 = st.columns(2)
                with col1:
                    if st.button("🔄 Rerun Analysis", key="rerun_analysis_analysis"):
                        st.session_state.analysis_result = None
                        st.rerun()
                with col2:
                    if st.button("✖ Close Analysis", key="close_analysis_analysis"):
                        st.session_state.show_analysis = False
                        st.session_state.analysis_result = None
                        st.rerun()
    with scol:
        st.subheader("Live Summary")
        total = len(questions)
        passed = sum(1 for v in validation_status.values() if v == 'pass')
        failed = sum(1 for v in validation_status.values() if v == 'fail')
        pending = max(0, total - passed - failed)
        st.metric("Total", total)
        st.metric("Passed", passed)
        st.metric("Failed", failed)
        st.metric("Pending", pending)
        failed_ids = [qid for qid, status in validation_status.items() if status == 'fail']
        # Download button above failed IDs
        if failed_ids:
            # Prepare failed info with reasons
            failed_lines = []
            for qid in failed_ids:
                reasons = st.session_state.fail_reasons.get(qid, {}).get('reasons', [])
                other_text = st.session_state.fail_reasons.get(qid, {}).get('other_text', '')
                line = f"{qid} | Reasons: {', '.join(reasons)}"
                if other_text:
                    line += f" | Other: {other_text}"
                failed_lines.append(line)
            failed_txt = io.StringIO("\n".join(failed_lines))
            st.download_button("Download Failed IDs (.txt)", data=failed_txt.getvalue(), file_name="failed_questions.txt", mime="text/plain", key="download_failed_ids_main")
            st.markdown("**Failed Question IDs:**")
            for qid in failed_ids:
                st.code(qid)

# --- Gap Analysis Page ---
elif st.session_state.show_gap_analysis:
    st.title("🔍 Gap Analysis")
    
    # Home button
    if st.button("🏠 Home", key="home_btn_gap_analysis"):
        st.session_state.show_gap_analysis = False
        st.session_state.gap_analysis_standard = ''
        st.session_state.gap_analysis_result = None
        st.session_state.gap_analysis_issue = None
        st.rerun()
    
    # Standard input section
    st.subheader("Enter Standard External ID")
    col1, col2 = st.columns([4, 1])
    with col1:
        standard_input = st.text_input(
            "Standard External ID",
            value=st.session_state.gap_analysis_standard,
            placeholder="e.g., CCSS.MATH.CONTENT.6.SP.B.5.A+1",
            key="gap_analysis_standard_input"
        )
    with col2:
        st.write("")  # Add some spacing to align with text input
        if st.button("Submit", key="gap_analysis_submit_btn", use_container_width=True):
            if standard_input:
                try:
                    # Fetch standard details
                    standard_details = get_standard_details_by_external_id(standard_input)
                    if standard_details:
                        st.session_state.gap_analysis_standard = standard_input
                        st.rerun()
                    else:
                        st.error("No standard found with the provided external ID")
                except Exception as e:
                    st.error(f"Error fetching standard details: {str(e)}")
            else:
                st.error("Please enter a standard external ID")
    
    # Bulk Analysis section
    st.markdown("---")
    st.subheader("Bulk Analysis")
    st.markdown("Enter multiple standard names (one per line):")
    
    bulk_standards_input = st.text_area(
        "Standards List",
        value=st.session_state.bulk_analysis_input,
        placeholder="CCSS.MATH.CONTENT.6.G.A.1+5\nCCSS.MATH.CONTENT.6.EE.B.7+5",
        height=150,
        key="bulk_analysis_standards_input"
    )
    
    # Update session state with the input value
    st.session_state.bulk_analysis_input = bulk_standards_input
    
    col1, col2 = st.columns([1, 1])
    with col1:
        if st.button("Submit for Bulk Analysis", key="bulk_analysis_submit_btn", use_container_width=True):
            st.info("Submit button clicked!")  # Debug message
            if bulk_standards_input and bulk_standards_input.strip():
                # Parse standards from input
                standards_list = [s.strip() for s in bulk_standards_input.split('\n') if s.strip()]
                st.info(f"Found {len(standards_list)} standards: {standards_list[:3]}...")  # Debug message
                if standards_list:
                    # Set session state for bulk analysis
                    st.session_state.show_bulk_analysis = True
                    st.session_state.bulk_analysis_standards = bulk_standards_input
                    st.session_state.bulk_analysis_results = None
                    st.session_state.regenerate_standard = ''
                    
                    # Show success message
                    st.success(f"✅ Submitted {len(standards_list)} standards for bulk analysis. Redirecting...")
                    
                    # Force rerun to navigate to bulk analysis page
                    st.rerun()
                else:
                    st.error("Please enter at least one valid standard")
            else:
                st.error("Please enter standards")
    
    with col2:
        if st.button("Clear Bulk Analysis", key="bulk_analysis_clear_btn", use_container_width=True):
            st.info("Clear button clicked!")  # Debug message
            # Clear the text input
            st.session_state.bulk_analysis_input = ''
            st.rerun()
    
    # Individual Gap Analysis section
    if st.session_state.gap_analysis_standard:
        st.markdown("---")
        st.subheader("Individual Gap Analysis")
        st.markdown("Choose the type of gap you want to analyze:")
        
        # Four buttons in a row
        col1, col2, col3, col4 = st.columns(4)
        
        with col1:
            if st.button("Easy questions are not generated", key="gap_easy_btn", use_container_width=True):
                st.session_state.gap_analysis_issue = "Easy questions are not generated"
                st.rerun()
        
        with col2:
            if st.button("Medium Questions are not generated", key="gap_medium_btn", use_container_width=True):
                st.session_state.gap_analysis_issue = "Medium Questions are not generated"
                st.rerun()
        
        with col3:
            if st.button("Hard Questions are not generated", key="gap_hard_btn", use_container_width=True):
                st.session_state.gap_analysis_issue = "Hard Questions are not generated"
                st.rerun()
        
        with col4:
            if st.button("No Questions are Generated", key="gap_none_btn", use_container_width=True):
                st.session_state.gap_analysis_issue = "No Questions are Generated"
                st.rerun()
        
        # Show analysis results if issue is selected
        if st.session_state.gap_analysis_issue:
            st.markdown("---")
            st.subheader(f"Analysis for: {st.session_state.gap_analysis_issue}")
            
            # Run analysis if not already done
            if not st.session_state.gap_analysis_result:
                with st.spinner("Analyzing gap..."):
                    standard_details = get_standard_details_by_external_id(st.session_state.gap_analysis_standard)
                    st.session_state.gap_analysis_result = analyze_gap(standard_details, st.session_state.gap_analysis_issue)
            
            # Display results
            if st.session_state.gap_analysis_result:
                result = st.session_state.gap_analysis_result
                if 'error' in result:
                    st.error(result['error'])
                else:
                    st.markdown("### Analysis Results")
                    
                    # Display the formatted analysis
                    st.markdown(result['analysis'])
                    
                    # Add some styling for better readability
                    st.markdown("---")
                    st.markdown("### Summary")
                    st.info("The analysis above shows a side-by-side comparison of current vs suggested difficulty definitions. Review the changes carefully to ensure they align with your requirements.")
                    
                    # Show raw output in expander
                    with st.expander("Show Raw LLM Output"):
                        st.code(result['raw_output'])
            
            # Reset and rerun buttons
            col1, col2 = st.columns(2)
            with col1:
                if st.button("🔄 Rerun Analysis", key="rerun_gap_analysis_btn"):
                    st.session_state.gap_analysis_result = None
                    st.rerun()
            with col2:
                if st.button("✖ Reset", key="reset_gap_analysis_btn"):
                    st.session_state.gap_analysis_issue = None
                    st.session_state.gap_analysis_result = None
                    st.rerun()

# --- Placeholder Override Page ---
elif st.session_state.show_placeholder_override:
    st.title("⚙️ Placeholder Override")
    
    # Home button
    if st.button("🏠 Home", key="home_btn_placeholder_override"):
        st.session_state.show_placeholder_override = False
        st.session_state.placeholder_override_category = None
        st.session_state.placeholder_override_subtype = None
        st.session_state.placeholder_override_action = None
        st.rerun()
    
    # Show category selection if no category is selected yet
    if not st.session_state.placeholder_override_category:
        st.markdown("Select the category:")
        col1, col2 = st.columns(2)
        
        with col1:
            if st.button("Multiselect", key="multiselect_btn", use_container_width=True):
                st.session_state.placeholder_override_category = "Multiselect"
                st.rerun()
        
        with col2:
            if st.button("MCQ", key="mcq_btn", use_container_width=True):
                st.session_state.placeholder_override_category = "MCQ"
                st.rerun()
    
    # Show subtype selection based on selected category
    elif st.session_state.placeholder_override_category and not st.session_state.placeholder_override_subtype:
        st.markdown(f"**Selected Category:** {st.session_state.placeholder_override_category}")
        st.markdown("Select the type:")
        col1, col2 = st.columns(2)
        
        with col1:
            if st.button("NSB", key="nsb_btn", use_container_width=True):
                st.session_state.placeholder_override_subtype = "NSB"
                st.rerun()
        
        with col2:
            if st.button("SB", key="sb_btn", use_container_width=True):
                st.session_state.placeholder_override_subtype = "SB"
                st.rerun()
    
    # Show action options based on selected category and subtype
    elif st.session_state.placeholder_override_category and st.session_state.placeholder_override_subtype and not st.session_state.placeholder_override_action:
        st.markdown(f"**Selected Category:** {st.session_state.placeholder_override_category}")
        st.markdown(f"**Selected Type:** {st.session_state.placeholder_override_subtype}")
        st.markdown("Select the action:")
        
        # For Multiselect, show the original options
        if st.session_state.placeholder_override_category == "Multiselect":
            col1, col2, col3 = st.columns(3)
            with col1:
                if st.session_state.placeholder_override_subtype == "NSB":
                    if st.button("Set Hard Over-ride", key="set_hard_override_nsb_btn", use_container_width=True):
                        st.session_state.placeholder_override_action = "set"
                        st.rerun()
                else:  # SB
                    if st.button("Set Hard Over-ride SB", key="set_hard_override_sb_btn", use_container_width=True):
                        st.session_state.placeholder_override_action = "set"
                        st.rerun()
            with col2:
                if st.session_state.placeholder_override_subtype == "NSB":
                    if st.button("Remove Hard Over-ride", key="remove_hard_override_nsb_btn", use_container_width=True):
                        st.session_state.placeholder_override_action = "remove"
                        st.rerun()
                else:  # SB
                    if st.button("Remove Hard Over-ride SB", key="remove_hard_override_sb_btn", use_container_width=True):
                        st.session_state.placeholder_override_action = "remove"
                        st.rerun()
            with col3:
                if st.session_state.placeholder_override_subtype == "NSB":
                    if st.button("Medium Override", key="medium_override_nsb_btn", use_container_width=True):
                        st.session_state.placeholder_override_action = "medium"
                        st.rerun()
                else:  # SB
                    if st.button("Medium Override SB", key="medium_override_sb_btn", use_container_width=True):
                        st.session_state.placeholder_override_action = "medium"
                        st.rerun()
        
        # For MCQ, show the new options
        elif st.session_state.placeholder_override_category == "MCQ":
            if st.session_state.placeholder_override_subtype == "NSB":
                col1, col2, col3, col4 = st.columns(4)
                
                with col1:
                    if st.button("Easy Override", key="easy_override_mcq_nsb_btn", use_container_width=True):
                        st.session_state.placeholder_override_action = "easy"
                        st.rerun()
                
                with col2:
                    if st.button("Medium Override", key="medium_override_mcq_nsb_btn", use_container_width=True):
                        st.session_state.placeholder_override_action = "medium"
                        st.rerun()
                
                with col3:
                    if st.button("Hard Override", key="hard_override_mcq_nsb_btn", use_container_width=True):
                        st.session_state.placeholder_override_action = "hard"
                        st.rerun()
                
                with col4:
                    if st.button("Remove Override", key="remove_override_mcq_nsb_btn", use_container_width=True):
                        st.session_state.placeholder_override_action = "remove"
                        st.rerun()
            
            elif st.session_state.placeholder_override_subtype == "SB":
                col1, col2, col3, col4 = st.columns(4)
                
                with col1:
                    if st.button("Easy Override", key="easy_override_mcq_sb_btn", use_container_width=True):
                        st.session_state.placeholder_override_action = "easy"
                        st.rerun()
                
                with col2:
                    if st.button("Medium Override", key="medium_override_mcq_sb_btn", use_container_width=True):
                        st.session_state.placeholder_override_action = "medium"
                        st.rerun()
                
                with col3:
                    if st.button("Hard Override", key="hard_override_mcq_sb_btn", use_container_width=True):
                        st.session_state.placeholder_override_action = "hard"
                        st.rerun()
                
                with col4:
                    if st.button("Remove Override", key="remove_override_mcq_sb_btn", use_container_width=True):
                        st.session_state.placeholder_override_action = "remove"
                        st.rerun()
    
    # Show action options based on selected type
    elif st.session_state.placeholder_override_type and not st.session_state.placeholder_override_action:
        st.markdown(f"**Selected Type:** {st.session_state.placeholder_override_type}")
        st.markdown("Select the action:")
        
        col1, col2 = st.columns(2)
        
        with col1:
            if st.session_state.placeholder_override_type == "NSB":
                if st.button("Set Hard Over-ride", key="set_hard_override_nsb_btn", use_container_width=True):
                    st.session_state.placeholder_override_action = "set"
                    st.rerun()
            else:  # SB
                if st.button("Set Hard Over-ride SB", key="set_hard_override_sb_btn", use_container_width=True):
                    st.session_state.placeholder_override_action = "set"
                    st.rerun()
        
        with col2:
            if st.session_state.placeholder_override_type == "NSB":
                if st.button("Remove Hard Over-ride", key="remove_hard_override_nsb_btn", use_container_width=True):
                    st.session_state.placeholder_override_action = "remove"
                    st.rerun()
            else:  # SB
                if st.button("Remove Hard Over-ride SB", key="remove_hard_override_sb_btn", use_container_width=True):
                    st.session_state.placeholder_override_action = "remove"
                    st.rerun()
    
    # Execute the database update
    elif st.session_state.placeholder_override_category and st.session_state.placeholder_override_subtype and st.session_state.placeholder_override_action:
        st.markdown(f"**Selected Category:** {st.session_state.placeholder_override_category}")
        st.markdown(f"**Selected Type:** {st.session_state.placeholder_override_subtype}")
        
        # Determine action text for display
        if st.session_state.placeholder_override_category == "Multiselect":
            action_text = "Set Hard Override" if st.session_state.placeholder_override_action == "set" else "Remove Hard Override"
        elif st.session_state.placeholder_override_category == "MCQ":
            action_text = f"{st.session_state.placeholder_override_action.title()} Override"
        
        st.markdown(f"**Selected Action:** {action_text}")
        
        # Execute the appropriate database update
        with st.spinner("Updating database..."):
            if st.session_state.placeholder_override_category == "Multiselect":
                if st.session_state.placeholder_override_subtype == "NSB":
                    if st.session_state.placeholder_override_action == "set":
                        rows_updated = update_nsb_hard_override(True)
                    elif st.session_state.placeholder_override_action == "remove":
                        rows_updated = update_nsb_hard_override(False)
                    elif st.session_state.placeholder_override_action == "medium":
                        rows_updated = update_nsb_medium_override()
                    else:
                        rows_updated = 0
                else:  # SB
                    if st.session_state.placeholder_override_action == "set":
                        rows_updated = update_sb_hard_override(True)
                    elif st.session_state.placeholder_override_action == "remove":
                        rows_updated = update_sb_hard_override(False)
                    elif st.session_state.placeholder_override_action == "medium":
                        rows_updated = update_sb_medium_override()
                    else:
                        rows_updated = 0
            elif st.session_state.placeholder_override_category == "MCQ":
                if st.session_state.placeholder_override_subtype == "NSB":
                    if st.session_state.placeholder_override_action == "easy":
                        rows_updated = update_mcq_nsb_easy_override()
                    elif st.session_state.placeholder_override_action == "medium":
                        rows_updated = update_mcq_nsb_medium_override()
                    elif st.session_state.placeholder_override_action == "hard":
                        rows_updated = update_mcq_nsb_hard_override()
                    elif st.session_state.placeholder_override_action == "remove":
                        rows_updated = update_mcq_nsb_remove_override()
                    else:
                        rows_updated = 0
                elif st.session_state.placeholder_override_subtype == "SB":
                    if st.session_state.placeholder_override_action == "easy":
                        rows_updated = update_mcq_sb_easy_override()
                    elif st.session_state.placeholder_override_action == "medium":
                        rows_updated = update_mcq_sb_medium_override()
                    elif st.session_state.placeholder_override_action == "hard":
                        rows_updated = update_mcq_sb_hard_override()
                    elif st.session_state.placeholder_override_action == "remove":
                        rows_updated = update_mcq_sb_remove_override()
                    else:
                        rows_updated = 0
                else:
                    rows_updated = 0
            else:
                rows_updated = 0
        
        if rows_updated > 0:
            if st.session_state.placeholder_override_category == "Multiselect":
                if st.session_state.placeholder_override_action == "medium":
                    st.success(f"✅ Successfully set Medium Override for {st.session_state.placeholder_override_subtype}! {rows_updated} row(s) updated.")
                else:
                    action_text = "set" if st.session_state.placeholder_override_action == "set" else "removed"
                    st.success(f"✅ Successfully {action_text} Hard Override for {st.session_state.placeholder_override_subtype}! {rows_updated} row(s) updated.")
            elif st.session_state.placeholder_override_category == "MCQ":
                if st.session_state.placeholder_override_action == "remove":
                    st.success(f"✅ Successfully removed override for MCQ {st.session_state.placeholder_override_subtype}! {rows_updated} row(s) updated.")
                else:
                    st.success(f"✅ Successfully set {st.session_state.placeholder_override_action} override for MCQ {st.session_state.placeholder_override_subtype}! {rows_updated} row(s) updated.")
        else:
            st.error(f"❌ Failed to update database for {st.session_state.placeholder_override_category} {st.session_state.placeholder_override_subtype}")
        
        # Reset and go back options
        col1, col2 = st.columns(2)
        with col1:
            if st.button("🔄 Reset", key="reset_placeholder_override_btn"):
                st.session_state.placeholder_override_category = None
                st.session_state.placeholder_override_subtype = None
                st.session_state.placeholder_override_action = None
                st.rerun()
        with col2:
            if st.button("🏠 Go to Home", key="go_home_placeholder_override_btn"):
                st.session_state.show_placeholder_override = False
                st.session_state.placeholder_override_category = None
                st.session_state.placeholder_override_subtype = None
                st.session_state.placeholder_override_action = None
                st.rerun() 

# --- Bulk Analysis Page ---
elif st.session_state.show_bulk_analysis:
    st.title("📊 Bulk Analysis Results")
    
    # Home button
    if st.button("🏠 Home", key="home_btn_bulk_analysis"):
        st.session_state.show_bulk_analysis = False
        st.session_state.bulk_analysis_standards = ''
        st.session_state.bulk_analysis_results = None
        st.session_state.regenerate_standard = ''
        st.session_state.bulk_analysis_input = ''
        st.rerun()
    
    # Back to Gap Analysis button
    if st.button("← Back to Gap Analysis", key="back_to_gap_analysis_btn"):
        st.session_state.show_bulk_analysis = False
        st.rerun()
    
    # Show analysis results
    if st.session_state.bulk_analysis_standards:
        st.markdown("---")
        st.subheader("Analysis Results")
        
        # Debug information
        st.info(f"Analyzing {len(st.session_state.bulk_analysis_standards.split('\n'))} standards...")
        
        # Show loading state if results are not yet available
        if not st.session_state.bulk_analysis_results:
            with st.spinner("Analyzing standards..."):
                try:
                    standards_list = [s.strip() for s in st.session_state.bulk_analysis_standards.split('\n') if s.strip()]
                    st.info(f"Processing {len(standards_list)} standards: {', '.join(standards_list[:3])}{'...' if len(standards_list) > 3 else ''}")
                    
                    # Run the analysis
                    st.session_state.bulk_analysis_results = analyze_bulk_gaps(standards_list)
                    
                    if st.session_state.bulk_analysis_results:
                        st.success(f"✅ Analysis completed for {len(st.session_state.bulk_analysis_results)} standards!")
                    else:
                        st.error("❌ Analysis failed to return results")
                        
                except Exception as e:
                    st.error(f"❌ Error during analysis: {str(e)}")
                    st.session_state.bulk_analysis_results = []
        
        # Display results in table format
        if st.session_state.bulk_analysis_results:
            results = st.session_state.bulk_analysis_results
            
            # Create a DataFrame for better display
            import pandas as pd
            df = pd.DataFrame(results)
            
            # Display the table
            st.dataframe(
                df,
                column_config={
                    "sno": "S.No",
                    "standard_name": "Standard Name",
                    "standard_id": "Standard ID",
                    "output": "Output",
                    "issue": "Issue",
                    "where_is_issue": "Where is the Issue",
                    "current_difficulty_matrix": "Current Difficulty Matrix",
                    "updated_difficulty": "Updated Difficulty",
                    "stimulus": "Stimulus"
                },
                hide_index=True,
                use_container_width=True
            )
            
            # Summary statistics
            st.markdown("---")
            st.subheader("Summary")
            total_standards = len(results)
            issues_found = sum(1 for r in results if r['output'].lower() == 'yes')
            no_issues = sum(1 for r in results if r['output'].lower() == 'no')
            errors = sum(1 for r in results if r['output'].lower() == 'error')
            
            col1, col2, col3, col4 = st.columns(4)
            with col1:
                st.metric("Total Standards", total_standards)
            with col2:
                st.metric("Issues Found", issues_found)
            with col3:
                st.metric("No Issues", no_issues)
            with col4:
                st.metric("Errors", errors)
            
            # Regenerate specific standard section
            st.markdown("---")
            st.subheader("Regenerate Specific Standard")
            st.markdown("Do you need to regenerate any particular standard?")
            
            col1, col2 = st.columns([3, 1])
            with col1:
                regenerate_input = st.text_input(
                    "Enter Standard Name to Regenerate",
                    value=st.session_state.regenerate_standard,
                    placeholder="e.g., CCSS.MATH.CONTENT.6.G.A.1+5",
                    key="regenerate_standard_input"
                )
            with col2:
                st.write("")  # Add some spacing to align with text input
                if st.button("Regenerate", key="regenerate_standard_btn", use_container_width=True):
                    if regenerate_input:
                        try:
                            # Find the standard in the results
                            standard_found = False
                            for result in results:
                                if result['standard_name'] == regenerate_input:
                                    # Remove this result and regenerate
                                    results.remove(result)
                                    
                                    # Regenerate this specific standard
                                    new_result = analyze_bulk_gaps([regenerate_input])
                                    if new_result:
                                        results.append(new_result[0])
                                        # Update the S.No
                                        for i, r in enumerate(results):
                                            r['sno'] = i + 1
                                    
                                    standard_found = True
                                    st.session_state.bulk_analysis_results = results
                                    st.session_state.regenerate_standard = ''
                                    st.success(f"✅ Successfully regenerated analysis for {regenerate_input}")
                                    st.rerun()
                                    break
                            
                            if not standard_found:
                                st.error(f"Standard '{regenerate_input}' not found in the analysis results")
                        except Exception as e:
                            st.error(f"Error regenerating standard: {str(e)}")
                    else:
                        st.error("Please enter a standard name to regenerate")
            
            # Download results
            st.markdown("---")
            st.subheader("Download Results")
            
            # Convert to CSV for download
            csv = df.to_csv(index=False)
            st.download_button(
                label="📥 Download Analysis Results (CSV)",
                data=csv,
                file_name="bulk_analysis_results.csv",
                mime="text/csv"
            )
    else:
        st.warning("No standards data found. Please go back and submit standards for analysis.")

# --- Deactivate Page ---
elif st.session_state.show_deactivate_page:
    st.title("🚫 Deactivate Questions")
    
    # Home button
    if st.button("🏠 Home", key="home_btn_deactivate"):
        st.session_state.show_deactivate_page = False
        st.session_state.deactivate_ids_input = ''
        st.session_state.deactivate_result = None
        st.rerun()
    
    # Input section
    st.subheader("Enter Question IDs to Deactivate")
    st.markdown("Enter one or more question IDs (one per line) to deactivate them:")
    
    deactivate_ids_input = st.text_area(
        "Question IDs",
        value=st.session_state.deactivate_ids_input,
        placeholder="Enter IDs here...\nExample:\n139d8d6b-7176-47b8-bef4-48806b2a2d24\ndbbec73e-db8c-4d49-9c93-dd7d87c83ad5",
        height=150,
        key="deactivate_ids_textarea"
    )
    
    # Update session state with the input value
    st.session_state.deactivate_ids_input = deactivate_ids_input
    
    col1, col2, col3 = st.columns([1, 1, 1])
    with col1:
        if st.button("🚫 Deactivate Questions", key="deactivate_submit_btn", use_container_width=True):
            if deactivate_ids_input and deactivate_ids_input.strip():
                # Parse IDs from input
                ids = [id.strip() for id in deactivate_ids_input.split('\n') if id.strip()]
                if ids:
                    try:
                        # Deactivate questions
                        with st.spinner("Deactivating questions..."):
                            result = deactivate_questions_by_ids(ids)
                            st.session_state.deactivate_result = result
                        
                        if result > 0:
                            st.success(f"✅ Successfully deactivated {result} out of {len(ids)} questions!")
                        else:
                            st.warning("⚠️ No questions were deactivated. Please check the IDs.")
                        
                        st.rerun()
                    except Exception as e:
                        st.error(f"❌ Error deactivating questions: {str(e)}")
                else:
                    st.error("Please enter at least one valid question ID")
            else:
                st.error("Please enter question IDs")
    
    with col2:
        if st.button("✅ Activate Questions", key="activate_submit_btn", use_container_width=True):
            if deactivate_ids_input and deactivate_ids_input.strip():
                # Parse IDs from input
                ids = [id.strip() for id in deactivate_ids_input.split('\n') if id.strip()]
                if ids:
                    try:
                        # Activate questions
                        with st.spinner("Activating questions..."):
                            result = activate_questions(ids)
                            st.session_state.activate_result = result
                        
                        if result > 0:
                            st.success(f"✅ Successfully activated {result} out of {len(ids)} questions!")
                        else:
                            st.warning("⚠️ No questions were activated. Please check the IDs.")
                        
                        st.rerun()
                    except Exception as e:
                        st.error(f"❌ Error activating questions: {str(e)}")
                else:
                    st.error("Please enter at least one valid question ID")
            else:
                st.error("Please enter question IDs")
    
    with col3:
        if st.button("🗑️ Clear Input", key="deactivate_clear_btn", use_container_width=True):
            st.session_state.deactivate_ids_input = ''
            st.session_state.deactivate_result = None
            st.session_state.activate_result = None
            st.rerun()
    
    # Show results if available
    if st.session_state.deactivate_result is not None:
        st.markdown("---")
        st.subheader("Deactivation Results")
        st.info(f"**Deactivated:** {st.session_state.deactivate_result} questions")
        
        # Show the IDs that were processed
        if st.session_state.deactivate_ids_input:
            ids = [id.strip() for id in st.session_state.deactivate_ids_input.split('\n') if id.strip()]
            st.markdown("**Processed IDs:**")
            for qid in ids:
                st.code(qid)
    
    # Show activation results if available
    if st.session_state.get('activate_result') is not None:
        st.markdown("---")
        st.subheader("Activation Results")
        st.info(f"**Activated:** {st.session_state.activate_result} questions")
        
        # Show the IDs that were processed
        if st.session_state.deactivate_ids_input:
            ids = [id.strip() for id in st.session_state.deactivate_ids_input.split('\n') if id.strip()]
            st.markdown("**Processed IDs:**")
            for qid in ids:
                st.code(qid)
    
    # Instructions
    st.markdown("---")
    st.subheader("Instructions")
    st.markdown("""
    **How to use:**
    1. Enter one question ID per line in the text area above
    2. Click "Deactivate Questions" to set their status to 'inactive'
    3. The system will update the database and show you the results
    
    **Note:** This action cannot be undone. Make sure you have the correct IDs before proceeding.
    """)

# --- View Errors Page ---
elif st.session_state.show_view_errors_page:
    st.title("👁️ View Errors")
    
    # Home button
    if st.button("🏠 Home", key="home_btn_view_errors"):
        st.session_state.show_view_errors_page = False
        st.session_state.view_errors_ids_input = ''
        st.session_state.view_errors_question_status = None
        st.session_state.view_errors_selected_ids = []
        st.session_state.view_errors_action_message = ''
        st.rerun()
    
    # Step 1: Input section
    st.subheader("Step 1: Enter Question IDs")
    st.markdown("Enter one or more question IDs (one per line, comma, or space separated) to view their error status:")
    
    view_errors_ids_input = st.text_area(
        "Question IDs",
        value=st.session_state.view_errors_ids_input,
        placeholder="Enter IDs here...\nExample:\n139d8d6b-7176-47b8-bef4-48806b2a2d24\ndbbec73e-db8c-4d49-9c93-dd7d87c83ad5",
        height=150,
        key="view_errors_ids_textarea"
    )
    
    # Update session state with the input value
    st.session_state.view_errors_ids_input = view_errors_ids_input
    
    col1, col2 = st.columns([1, 1])
    with col1:
        if st.button("👁️ View Errors & Open Links", key="view_errors_submit_btn", use_container_width=True):
            if view_errors_ids_input and view_errors_ids_input.strip():
                # Parse IDs from input using regex for flexible splitting
                ids = [id.strip() for id in re.split(r'[\s,]+', view_errors_ids_input) if id.strip()]
                if ids:
                    try:
                        # Fetch question status
                        question_status = get_question_status_by_ids(ids)
                        st.session_state.view_errors_question_status = question_status
                        st.session_state.view_errors_selected_ids = ids
                        st.session_state.view_errors_action_message = ''
                        
                        # Open all URLs in new tabs
                        base_url = "https://app.athena.learnwith.ai/quiz-preview?contentId="
                        progress_text = st.empty()
                        progress_text.text("Opening questions in new tabs...")
                        for i, qid in enumerate(ids):
                            full_url = base_url + qid
                            webbrowser.open_new_tab(full_url)
                            time.sleep(0.5)
                            progress_text.text(f"Opening question {i+1} of {len(ids)}...")
                        progress_text.text("✅ All questions opened in new tabs!")
                        st.success(f"✅ Successfully opened {len(ids)} questions in new browser tabs!")
                        st.info(f"**Opened {len(ids)} questions:** {', '.join(ids[:5])}{'...' if len(ids) > 5 else ''}")
                        st.rerun()
                    except Exception as e:
                        st.error(f"❌ Error processing questions: {str(e)}")
                else:
                    st.error("Please enter at least one valid question ID")
            else:
                st.error("Please enter question IDs")
    with col2:
        if st.button("🗑️ Clear Input", key="view_errors_clear_btn", use_container_width=True):
            st.session_state.view_errors_ids_input = ''
            st.session_state.view_errors_question_status = None
            st.session_state.view_errors_selected_ids = []
            st.session_state.view_errors_action_message = ''
            st.rerun()
    
    # Step 2: Show question status and checkbox selection
    if st.session_state.view_errors_question_status and st.session_state.view_errors_selected_ids:
        st.markdown("---")
        st.subheader("Step 2: Question Status & Deactivation/Activation")
        status_df = st.session_state.view_errors_question_status
        st.dataframe(
            status_df,
            column_config={
                "Question id": "Question ID",
                "standard_id": "Standard ID",
                "Standard Name": "Standard Name",
                "last_modified_on": "Last Modified",
                "status": "Status"
            },
            hide_index=True,
            use_container_width=True
        )
        st.markdown("---")
        st.subheader("Select Questions to Deactivate or Activate")
        st.markdown("Check the boxes below for questions you want to deactivate or activate:")
        # Use a form for reliable checkbox state
        with st.form("deactivate_activate_form"):
            selected_for_action = st.multiselect(
                "Select Question IDs:",
                [q["Question id"] for q in status_df],
                default=[],
                format_func=lambda x: f"{x} (Status: {[q['status'] for q in status_df if q['Question id']==x][0]})"
            )
            colA, colB, colC = st.columns(3)
            with colA:
                deactivate_btn = st.form_submit_button("🚫 Deactivate Selected")
            with colB:
                activate_btn = st.form_submit_button("✅ Activate Selected")
            with colC:
                refresh_btn = st.form_submit_button("🔄 Refresh Status")
        # Action logic
        action_message = ""
        if deactivate_btn and selected_for_action:
            try:
                result = deactivate_questions_by_ids(selected_for_action)
                if result > 0:
                    action_message = f"✅ Successfully deactivated {result} out of {len(selected_for_action)} selected questions!"
                else:
                    action_message = "⚠️ No questions were deactivated. Please check the IDs."
                # Refresh status
                st.session_state.view_errors_question_status = get_question_status_by_ids(st.session_state.view_errors_selected_ids)
            except Exception as e:
                action_message = f"❌ Error deactivating questions: {str(e)}"
        elif activate_btn and selected_for_action:
            try:
                result = activate_questions(selected_for_action)
                if result > 0:
                    action_message = f"✅ Successfully activated {result} out of {len(selected_for_action)} selected questions!"
                else:
                    action_message = "⚠️ No questions were activated. Please check the IDs."
                # Refresh status
                st.session_state.view_errors_question_status = get_question_status_by_ids(st.session_state.view_errors_selected_ids)
            except Exception as e:
                action_message = f"❌ Error activating questions: {str(e)}"
        elif refresh_btn:
            st.session_state.view_errors_question_status = get_question_status_by_ids(st.session_state.view_errors_selected_ids)
            action_message = "✅ Status refreshed!"
        elif (deactivate_btn or activate_btn) and not selected_for_action:
            action_message = "⚠️ No questions selected for action. Check the boxes above to select questions."
        # Show action message
        if action_message:
            st.info(action_message)
        # Always show the form and buttons after any action
    st.markdown("---")
    st.subheader("Instructions")
    st.markdown("""
    **How to use:**
    1. **Step 1:** Enter question IDs (one per line, comma, or space separated) and click "View Errors & Open Links"
    2. **Step 2:** Click the generated links to open questions in new browser tabs
    3. **Step 3:** Review the questions and select the IDs for deactivation or activation
    4. **Step 4:** Click "Deactivate Selected" or "Activate Selected" to perform the action
    5. **Step 5:** Click "Refresh Status" to update the status table
    
    **Note:** The deactivation/activation action cannot be undone. Make sure you have reviewed the questions before performing the action.
    """)

# --- LO Based Page ---
elif st.session_state.show_lo_based_page:
    st.title("📊 LO Based Analysis")
    
    # Home button
    if st.button("🏠 Home", key="home_btn_lo_based"):
        st.session_state.show_lo_based_page = False
        st.session_state.lo_based_standard_id = ''
        st.session_state.lo_based_results = None
        st.rerun()
    
    # Standard ID Input
    st.subheader("Enter Standard ID")
    st.markdown("Enter the standard external ID to analyze LO (Learning Objective) based data:")
    
    col1, col2 = st.columns([4, 1])
    with col1:
        standard_id_input = st.text_input(
            "Standard External ID",
            placeholder="e.g., CCSS.MATH.CONTENT.6.SP.B.4+4",
            value=st.session_state.lo_based_standard_id,
            key="lo_based_standard_input"
        )
    with col2:
        st.write("")  # Add some spacing to align with text input
        if st.button("Analyze", key="lo_based_submit_btn", use_container_width=True):
            if standard_id_input:
                try:
                    with st.spinner("Fetching LO Based data..."):
                        results = get_lo_based_data(standard_id_input)
                    
                    if results:
                        st.session_state.lo_based_standard_id = standard_id_input
                        st.session_state.lo_based_results = results
                        st.rerun()
                    else:
                        st.error("No LO Based data found for the provided standard ID")
                except Exception as e:
                    st.error(f"Error fetching LO Based data: {str(e)}")
            else:
                st.error("Please enter a standard external ID")
    
    # Display Results
    if st.session_state.lo_based_results:
        st.markdown("---")
        st.subheader(f"LO Based Results for: {st.session_state.lo_based_standard_id}")
        
        # Convert results to DataFrame for better display
        import pandas as pd
        
        # Prepare data for display
        display_data = []
        for row in st.session_state.lo_based_results:
            display_data.append({
                'LO ID': row['id'],
                'LO Value': row['value'],
                'Content Count': row['content_count'] or 0
            })
        
        if display_data:
            df = pd.DataFrame(display_data)
            
            # Display summary metrics
            col1, col2, col3 = st.columns(3)
            with col1:
                st.metric("Total LOs", len(display_data))
            with col2:
                total_content = sum(row['Content Count'] for row in display_data)
                st.metric("Total Content", total_content)
            with col3:
                avg_content = total_content / len(display_data) if display_data else 0
                st.metric("Avg Content per LO", f"{avg_content:.1f}")
            
            # Display the table
            st.markdown("---")
            st.subheader("LO Based Data Table")
            st.dataframe(df, use_container_width=True)
            
            # Deactivate Active LOs section
            st.markdown("---")
            st.subheader("Deactivate Active LOs")
            st.markdown("Click the buttons below to deactivate specific active LOs:")
            
            for i, row in enumerate(st.session_state.lo_based_results):
                col1, col2, col3 = st.columns([3, 1, 1])
                with col1:
                    st.write(f"**{row['value']}** (ID: {row['id']}) - Content Count: {row['content_count'] or 0}")
                with col2:
                    if st.button(f"❌ Deactivate", key=f"deactivate_lo_{row['id']}_btn", use_container_width=True):
                        try:
                            result = update_lo_status(row['id'], 0)  # Set to inactive
                            if result > 0:
                                st.success(f"✅ Successfully deactivated LO: {row['value']}")
                                # Clear cache and refresh
                                st.cache_data.clear()
                                st.session_state.lo_based_results = None
                                st.session_state.inactive_lo_results = None
                                st.rerun()
                            else:
                                st.error(f"❌ Failed to deactivate LO: {row['value']}")
                        except Exception as e:
                            st.error(f"❌ Error deactivating LO: {str(e)}")
                with col3:
                    if st.button(f"🔄 Refresh", key=f"refresh_active_lo_{row['id']}_btn", use_container_width=True):
                        st.cache_data.clear()
                        st.session_state.lo_based_results = None
                        st.session_state.inactive_lo_results = None
                        st.rerun()
            
            # Download button
            st.markdown("---")
            st.subheader("Download Results")
            
            # Convert to CSV
            csv = df.to_csv(index=False)
            st.download_button(
                label="📥 Download as CSV",
                data=csv,
                file_name=f"lo_based_data_{st.session_state.lo_based_standard_id.replace('.', '_').replace('+', '_')}.csv",
                mime="text/csv",
                key="download_lo_based_csv_btn"
            )
            
            # View Inactive LO button
            st.markdown("---")
            st.subheader("Inactive LOs")
            
            col1, col2 = st.columns([2, 1])
            with col1:
                if st.button("👁️ View Inactive LO", key="view_inactive_lo_btn", use_container_width=True):
                    try:
                        with st.spinner("Fetching inactive LOs..."):
                            inactive_results = get_inactive_lo_data(st.session_state.lo_based_standard_id)
                        st.session_state.show_inactive_lo = True
                        st.session_state.inactive_lo_results = inactive_results
                        st.rerun()
                    except Exception as e:
                        st.error(f"Error fetching inactive LOs: {str(e)}")
            
            with col2:
                if st.button("🔄 Refresh Analysis", key="refresh_lo_analysis_btn", use_container_width=True):
                    # Clear cache and refresh
                    st.cache_data.clear()
                    st.session_state.lo_based_results = None
                    st.session_state.show_inactive_lo = False
                    st.session_state.inactive_lo_results = None
                    st.rerun()
        else:
            st.info("No LO Based data available for this standard.")
        
        # Display Inactive LOs if available
        if st.session_state.show_inactive_lo and st.session_state.inactive_lo_results:
            st.markdown("---")
            st.subheader("Inactive LOs")
            
            if st.session_state.inactive_lo_results:
                # Prepare inactive data for display
                inactive_display_data = []
                for row in st.session_state.inactive_lo_results:
                    inactive_display_data.append({
                        'LO ID': row['id'],
                        'LO Value': row['value'],
                        'Status': 'Inactive' if row['use_in_content_generation'] == 0 else 'Active'
                    })
                
                if inactive_display_data:
                    inactive_df = pd.DataFrame(inactive_display_data)
                    
                    # Display inactive LOs table
                    st.dataframe(inactive_df, use_container_width=True)
                    
                    # Toggle buttons for each inactive LO
                    st.markdown("---")
                    st.subheader("Activate LOs")
                    
                    for i, row in enumerate(st.session_state.inactive_lo_results):
                        col1, col2, col3 = st.columns([3, 1, 1])
                        with col1:
                            st.write(f"**{row['value']}** (ID: {row['id']})")
                        with col2:
                            if st.button(f"✅ Activate", key=f"activate_lo_{row['id']}_btn", use_container_width=True):
                                try:
                                    result = update_lo_status(row['id'], 1)  # Set to active
                                    if result > 0:
                                        st.success(f"✅ Successfully activated LO: {row['value']}")
                                        # Clear cache and refresh
                                        st.cache_data.clear()
                                        st.session_state.lo_based_results = None
                                        st.session_state.inactive_lo_results = None
                                        st.rerun()
                                    else:
                                        st.error(f"❌ Failed to activate LO: {row['value']}")
                                except Exception as e:
                                    st.error(f"❌ Error activating LO: {str(e)}")
                        with col3:
                            if st.button(f"🔄 Refresh", key=f"refresh_lo_{row['id']}_btn", use_container_width=True):
                                st.cache_data.clear()
                                st.session_state.lo_based_results = None
                                st.session_state.inactive_lo_results = None
                                st.rerun()
                else:
                    st.info("No inactive LOs found for this standard.")
            else:
                st.info("No inactive LOs found for this standard.")
        
        # Go back home button
        st.markdown("---")
        if st.button("🏠 Go to Home", key="go_home_lo_based_btn", use_container_width=True):
            st.session_state.show_lo_based_page = False
            st.session_state.lo_based_standard_id = ''
            st.session_state.lo_based_results = None
            st.session_state.show_inactive_lo = False
            st.session_state.inactive_lo_results = None
            st.rerun()

# --- EditQuestion Page ---
elif st.session_state.show_edit_question_page:
    st.title("✏️ Edit Question")
    
    # Home button
    if st.button("🏠 Home", key="home_btn_edit_question"):
        st.session_state.show_edit_question_page = False
        st.session_state.edit_question_ids_input = ''
        st.session_state.edit_question_ids_list = []
        st.session_state.edit_question_selected_id = None
        st.session_state.edit_question_content = None
        st.session_state.edit_question_edited_content = ''
        st.session_state.edit_question_update_status = None
        st.rerun()
    
    # Step 1: Input section
    if not st.session_state.edit_question_ids_list:
        st.subheader("Step 1: Enter Question IDs")
        st.markdown("Enter one or more question IDs (one per line, comma, or space separated) to edit their content:")
        
        edit_question_ids_input = st.text_area(
            "Question IDs",
            value=st.session_state.edit_question_ids_input,
            placeholder="Enter IDs here...\nExample:\n0372bce0-cc38-41f7-8b78-94058f87c10b\ndbbec73e-db8c-4d49-9c93-dd7d87c83ad5",
            height=150,
            key="edit_question_ids_textarea"
        )
        
        # Update session state with the input value
        st.session_state.edit_question_ids_input = edit_question_ids_input
        
        col1, col2 = st.columns([1, 1])
        with col1:
            if st.button("✏️ Edit Questions", key="edit_question_submit_btn", use_container_width=True):
                if edit_question_ids_input and edit_question_ids_input.strip():
                    # Parse IDs from input using regex for flexible splitting
                    ids = [id.strip() for id in re.split(r'[\s,]+', edit_question_ids_input) if id.strip()]
                    if ids:
                        st.session_state.edit_question_ids_list = ids
                        st.session_state.edit_question_selected_id = None
                        st.session_state.edit_question_content = None
                        st.session_state.edit_question_edited_content = ''
                        st.session_state.edit_question_update_status = None
                        st.success(f"✅ Successfully parsed {len(ids)} question IDs!")
                        st.rerun()
                    else:
                        st.error("Please enter at least one valid question ID")
                else:
                    st.error("Please enter question IDs")
        with col2:
            if st.button("🗑️ Clear Input", key="edit_question_clear_btn", use_container_width=True):
                st.session_state.edit_question_ids_input = ''
                st.session_state.edit_question_ids_list = []
                st.session_state.edit_question_selected_id = None
                st.session_state.edit_question_content = None
                st.session_state.edit_question_edited_content = ''
                st.session_state.edit_question_update_status = None
                st.rerun()
    
    # Step 2: Question ID selection and content editing
    elif st.session_state.edit_question_ids_list:
        st.subheader("Step 2: Select Question to Edit")
        st.info(f"**Total Questions:** {len(st.session_state.edit_question_ids_list)}")
        
        # Clear Input button at the top
        if st.button("🗑️ Clear Input & Start Over", key="edit_question_clear_step2_btn", use_container_width=True):
            st.session_state.edit_question_ids_input = ''
            st.session_state.edit_question_ids_list = []
            st.session_state.edit_question_selected_id = None
            st.session_state.edit_question_content = None
            st.session_state.edit_question_edited_content = ''
            st.session_state.edit_question_update_status = None
            st.rerun()
        
        # Layout: Question IDs on left, content on right
        left_col, right_col = st.columns([1, 2])
        
        with left_col:
            st.markdown("**Question IDs:**")
            for qid in st.session_state.edit_question_ids_list:
                if st.button(
                    qid,
                    key=f"edit_question_id_{qid}",
                    use_container_width=True,
                    type="primary" if st.session_state.edit_question_selected_id == qid else "secondary"
                ):
                    st.session_state.edit_question_selected_id = qid
                    st.session_state.edit_question_content = None
                    st.session_state.edit_question_edited_content = ''
                    st.session_state.edit_question_update_status = None
                    st.rerun()
        
        with right_col:
            if st.session_state.edit_question_selected_id:
                st.markdown(f"**Selected Question ID:** `{st.session_state.edit_question_selected_id}` [View in Athena](https://app.athena.learnwith.ai/quiz-preview?contentId={st.session_state.edit_question_selected_id})")
                
                # Fetch content if not already loaded
                if st.session_state.edit_question_content is None:
                    with st.spinner("Fetching question content..."):
                        content = get_question_content_by_id(st.session_state.edit_question_selected_id)
                        if content:
                            st.session_state.edit_question_content = content
                            st.session_state.edit_question_edited_content = content
                        else:
                            st.error("Could not fetch content for this question ID")
                            st.rerun()
                
                # Display current content
                if st.session_state.edit_question_content:
                    st.markdown("**Current Content:**")
                    st.text_area(
                        "Current Content:",
                        value=st.session_state.edit_question_content,
                        height=200,
                        key="edit_question_current_content_display",
                        disabled=True
                    )
                    
                    st.markdown("---")
                    st.markdown("**Edit Content:**")
                    
                    # Editable content area
                    edited_content = st.text_area(
                        "Edit the content below:",
                        value=st.session_state.edit_question_edited_content,
                        height=300,
                        key="edit_question_editable_content"
                    )
                    
                    # Update session state with edited content
                    st.session_state.edit_question_edited_content = edited_content
                    
                    # Update button
                    col1, col2 = st.columns(2)
                    with col1:
                        if st.button("💾 Update Content", key="edit_question_update_btn", use_container_width=True):
                            if edited_content and edited_content.strip():
                                try:
                                    with st.spinner("Updating question content..."):
                                        result = update_question_content(st.session_state.edit_question_selected_id, edited_content)
                                    
                                    if result > 0:
                                        st.session_state.edit_question_update_status = f"✅ Successfully updated content for question ID: {st.session_state.edit_question_selected_id}"
                                        st.session_state.edit_question_content = edited_content
                                        st.success(st.session_state.edit_question_update_status)
                                    else:
                                        st.session_state.edit_question_update_status = f"❌ Failed to update content for question ID: {st.session_state.edit_question_selected_id}"
                                        st.error(st.session_state.edit_question_update_status)
                                except Exception as e:
                                    st.session_state.edit_question_update_status = f"❌ Error updating content: {str(e)}"
                                    st.error(st.session_state.edit_question_update_status)
                            else:
                                st.error("Please enter valid content to update")
                    
                    with col2:
                        if st.button("🔄 Reset to Original", key="edit_question_reset_btn", use_container_width=True):
                            st.session_state.edit_question_edited_content = st.session_state.edit_question_content
                            st.session_state.edit_question_update_status = None
                            st.rerun()
                    
                    # Show update status
                    if st.session_state.edit_question_update_status:
                        st.info(st.session_state.edit_question_update_status)
            else:
                st.info("👈 Select a question ID from the left to start editing")
    
    # Instructions
    st.markdown("---")
    st.subheader("Instructions")
    st.markdown("""
    **How to use:**
    1. **Step 1:** Enter question IDs (one per line, comma, or space separated) and click "Edit Questions"
    2. **Step 2:** Select a question ID from the left panel to load its content
    3. **Step 3:** Edit the content in the text area on the right
    4. **Step 4:** Click "Update Content" to save your changes to the database
    5. **Step 5:** Use "Reset to Original" to revert your changes before saving
    
         **Note:** This action will permanently update the question content in the database. Make sure to review your changes before saving.
     """)

# --- Edit_LO Page ---
elif st.session_state.show_edit_lo_page:
    st.title("📝 Edit Learning Objectives & Attributes")
    
    # Home button
    if st.button("🏠 Home", key="home_btn_edit_lo"):
        st.session_state.show_edit_lo_page = False
        st.session_state.edit_lo_standard_name = ''
        st.session_state.edit_lo_selected_type = None
        st.session_state.edit_lo_attributes_data = None
        st.session_state.edit_lo_edited_data = {}
        st.session_state.edit_lo_update_status = None
        st.rerun()
    
    # Step 1: Standard Name Input
    if not st.session_state.edit_lo_standard_name:
        st.subheader("Step 1: Enter Standard Name")
        st.markdown("Enter the standard external ID (e.g., CCSS.MATH.CONTENT.8.F.A.1+2):")
        
        col1, col2 = st.columns([4, 1])
        with col1:
            standard_name_input = st.text_input(
                "Standard External ID",
                placeholder="e.g., CCSS.MATH.CONTENT.8.F.A.1+2",
                key="edit_lo_standard_input"
            )
        with col2:
            st.write("")  # Add some spacing to align with text input
            if st.button("Load Standard", key="edit_lo_submit_btn", use_container_width=True):
                if standard_name_input:
                    st.session_state.edit_lo_standard_name = standard_name_input
                    st.session_state.edit_lo_selected_type = None
                    st.session_state.edit_lo_attributes_data = None
                    st.session_state.edit_lo_edited_data = {}
                    st.session_state.edit_lo_update_status = None
                    st.rerun()
                else:
                    st.error("Please enter a standard external ID")
    
    # Step 2: Attribute Type Selection and Editing
    elif st.session_state.edit_lo_standard_name:
        st.subheader("Step 2: Edit any of the following:")
        
        # Fetch standard details to get the standard ID
        standard_details = get_standard_details_by_external_id(st.session_state.edit_lo_standard_name)
        standard_id = "N/A"
        if standard_details:
            standard_id = standard_details[0]['standard_id']
        
        st.info(f"**Standard:** {st.session_state.edit_lo_standard_name}")
        st.info(f"**Standard ID:** `{standard_id}`")
        
        # Clear Input button at the top
        if st.button("🗑️ Clear Input & Start Over", key="edit_lo_clear_step2_btn", use_container_width=True):
            st.session_state.edit_lo_standard_name = ''
            st.session_state.edit_lo_selected_type = None
            st.session_state.edit_lo_attributes_data = None
            st.session_state.edit_lo_edited_data = {}
            st.session_state.edit_lo_update_status = None
            st.rerun()
        
        # Layout: Attribute types on left, content on right
        left_col, right_col = st.columns([1, 2])
        
        with left_col:
            st.markdown("**Attribute Types:**")
            
            # Define attribute types and their type_ids
            attribute_types = {
                "DifficultyDefinition": "faa5029f-2e4a-11f0-85fd-0eb28d3c3f3f",
                "LearningObj": "00c04bb1-90a4-11ee-8829-0eb28d3c3f3f",
                "AssessmentBound": "00c04a2b-90a4-11ee-8829-0eb28d3c3f3f",
                "Stimulus_Type": "e87ba42e-89ed-11ef-ae50-0eb28d3c3f3f",
                "Stimulus_Type_Specification": "23cad094-2737-11ef-bcb2-0eb28d3c3f3f",
                "Direct_Instructions": "3fc8eec4-161e-11f0-b555-0eb28d3c3f3f"
            }
            
            for attr_type, type_id in attribute_types.items():
                if st.button(
                    attr_type,
                    key=f"edit_lo_type_{attr_type}",
                    use_container_width=True,
                    type="primary" if st.session_state.edit_lo_selected_type == attr_type else "secondary"
                ):
                    st.session_state.edit_lo_selected_type = attr_type
                    st.session_state.edit_lo_attributes_data = None
                    st.session_state.edit_lo_edited_data = {}
                    st.session_state.edit_lo_update_status = None
                    st.rerun()
        
        with right_col:
            if st.session_state.edit_lo_selected_type:
                st.markdown(f"**Selected Type:** {st.session_state.edit_lo_selected_type}")
                
                # Fetch attributes if not already loaded
                if st.session_state.edit_lo_attributes_data is None:
                    with st.spinner(f"Fetching {st.session_state.edit_lo_selected_type} attributes..."):
                        type_id = attribute_types[st.session_state.edit_lo_selected_type]
                        attributes = get_standard_attributes_by_type(st.session_state.edit_lo_standard_name, type_id)
                        if attributes:
                            st.session_state.edit_lo_attributes_data = attributes
                            # Initialize edited data
                            for attr in attributes:
                                attr_id = attr['external_id']
                                if st.session_state.edit_lo_selected_type in ["DifficultyDefinition", "Stimulus_Type"]:
                                    st.session_state.edit_lo_edited_data[attr_id] = attr.get('properties', '')
                                else:
                                    st.session_state.edit_lo_edited_data[attr_id] = attr.get('value', '')
                        else:
                            st.error(f"No {st.session_state.edit_lo_selected_type} attributes found for this standard")
                            st.rerun()
                
                # Display and edit attributes
                if st.session_state.edit_lo_attributes_data:
                    st.markdown("**Current Attributes:**")
                    
                    for attr in st.session_state.edit_lo_attributes_data:
                        attr_id = attr['external_id']
                        attr_type = attr['attribute_type']
                        
                        st.markdown(f"---")
                        st.markdown(f"**Attribute ID:** `{attr_id}`")
                        st.markdown(f"**Type:** {attr_type}")
                        
                        # Determine if we should show value or properties
                        if st.session_state.edit_lo_selected_type in ["DifficultyDefinition", "Stimulus_Type"]:
                            # Show properties for these types
                            current_data = attr.get('properties', '')
                            st.markdown("**Current Properties:**")
                            st.text_area(
                                f"Properties for {attr_id}:",
                                value=current_data,
                                height=100,
                                key=f"edit_lo_current_{attr_id}",
                                disabled=True
                            )
                            
                            st.markdown("**Edit Properties:**")
                            edited_data = st.text_area(
                                f"Edit properties for {attr_id}:",
                                value=st.session_state.edit_lo_edited_data.get(attr_id, current_data),
                                height=150,
                                key=f"edit_lo_editable_{attr_id}"
                            )
                            st.session_state.edit_lo_edited_data[attr_id] = edited_data
                        else:
                            # Show value for other types
                            current_data = attr.get('value', '')
                            st.markdown("**Current Value:**")
                            st.text_area(
                                f"Value for {attr_id}:",
                                value=current_data,
                                height=100,
                                key=f"edit_lo_current_{attr_id}",
                                disabled=True
                            )
                            
                            st.markdown("**Edit Value:**")
                            edited_data = st.text_area(
                                f"Edit value for {attr_id}:",
                                value=st.session_state.edit_lo_edited_data.get(attr_id, current_data),
                                height=150,
                                key=f"edit_lo_editable_{attr_id}"
                            )
                            st.session_state.edit_lo_edited_data[attr_id] = edited_data
                        
                        # Update button for this attribute
                        if st.button(f"💾 Update {attr_id}", key=f"edit_lo_update_{attr_id}", use_container_width=True):
                            if edited_data and edited_data.strip():
                                try:
                                    with st.spinner(f"Updating {attr_id}..."):
                                        if st.session_state.edit_lo_selected_type in ["DifficultyDefinition", "Stimulus_Type"]:
                                            result = update_standard_attribute_properties_cached(attr_id, edited_data)
                                        else:
                                            result = update_standard_attribute_value_cached(attr_id, edited_data)
                                    
                                    if result > 0:
                                        st.session_state.edit_lo_update_status = f"✅ Successfully updated {attr_id}"
                                        st.success(st.session_state.edit_lo_update_status)
                                    else:
                                        st.session_state.edit_lo_update_status = f"❌ Failed to update {attr_id}"
                                        st.error(st.session_state.edit_lo_update_status)
                                except Exception as e:
                                    st.session_state.edit_lo_update_status = f"❌ Error updating {attr_id}: {str(e)}"
                                    st.error(st.session_state.edit_lo_update_status)
                            else:
                                st.error("Please enter valid data to update")
                        
                        # Show update status for this attribute
                        if st.session_state.edit_lo_update_status and attr_id in st.session_state.edit_lo_update_status:
                            st.info(st.session_state.edit_lo_update_status)
            else:
                st.info("👈 Select an attribute type from the left to start editing")
    
    # Instructions
    st.markdown("---")
    st.subheader("Instructions")
    st.markdown("""
    **How to use:**
    1. **Step 1:** Enter the standard external ID (e.g., CCSS.MATH.CONTENT.8.F.A.1+2) and click "Load Standard"
    2. **Step 2:** Select an attribute type from the left panel to load its data
    3. **Step 3:** Edit the values/properties in the text areas on the right
    4. **Step 4:** Click "Update [Attribute ID]" to save your changes to the database
    5. **Step 5:** Use "Clear Input & Start Over" to work with a different standard
    
    **Note:** This action will permanently update the standard attributes in the database. Make sure to review your changes before saving.
    
         **Attribute Types:**
     - **DifficultyDefinition & Stimulus_Type:** Edit the 'properties' field
     - **AssessmentBound, LearningObj, Stimulus_Type_Specification, Direct_Instructions:** Edit the 'value' field
     """)

# --- CustomPrompt Page ---
elif st.session_state.show_custom_prompt_page:
    st.title("🤖 Custom Prompt Analysis")
    
    # Home button
    if st.button("🏠 Home", key="home_btn_custom_prompt"):
        st.session_state.show_custom_prompt_page = False
        st.session_state.custom_prompt_standard_name = ''
        st.session_state.custom_prompt_config_id = '53fc3de4-277e-11f0-85fd-0eb28d3c3f3f'
        st.session_state.custom_prompt_question_ids_input = ''
        st.session_state.custom_prompt_input_mode = 'standard'
        st.session_state.custom_prompt_questions_data = None
        st.session_state.custom_prompt_text = ''
        st.session_state.custom_prompt_results = None
        st.session_state.custom_prompt_identified_ids = []
        st.session_state.custom_prompt_selected_saved = None
        st.rerun()
    
    # Step 1: Input Method Selection and Data Loading
    if not st.session_state.custom_prompt_questions_data:
        st.subheader("Step 1: Select Input Method and Load Questions")
        
        # Input mode selection
        input_mode = st.radio(
            "Select Input Method:",
            ["Standard Name & Config ID", "Question IDs"],
            index=0 if st.session_state.custom_prompt_input_mode == 'standard' else 1,
            key="custom_prompt_input_mode_radio"
        )
        st.session_state.custom_prompt_input_mode = 'standard' if input_mode == "Standard Name & Config ID" else 'question_ids'
        
        if st.session_state.custom_prompt_input_mode == 'standard':
            # Standard Name and Config ID input section
            st.markdown("**Enter the standard external ID and content generator config ID:**")
            
            col1, col2, col3 = st.columns([2, 2, 1])
            with col1:
                standard_name_input = st.text_input(
                    "Standard External ID",
                    value=st.session_state.custom_prompt_standard_name,
                    placeholder="e.g., CCSS.MATH.CONTENT.4.OA.A.1+1",
                    key="custom_prompt_standard_input"
                )
            with col2:
                config_id_input = st.text_input(
                    "Content Generator Config ID",
                    value=st.session_state.custom_prompt_config_id,
                    placeholder="e.g., 53fc3de4-277e-11f0-85fd-0eb28d3c3f3f",
                    key="custom_prompt_config_input"
                )
            with col3:
                st.write("")  # Add some spacing to align with text input
                if st.button("Load Questions", key="custom_prompt_submit_btn", use_container_width=True):
                    if standard_name_input and config_id_input:
                        with st.spinner("Fetching questions..."):
                            questions = get_questions_by_standard_and_config(standard_name_input, config_id_input)
                            
                            if questions:
                                st.session_state.custom_prompt_standard_name = standard_name_input
                                st.session_state.custom_prompt_config_id = config_id_input
                                st.session_state.custom_prompt_questions_data = questions
                                st.session_state.custom_prompt_text = ''
                                st.session_state.custom_prompt_results = None
                                st.session_state.custom_prompt_identified_ids = []
                                st.session_state.custom_prompt_selected_saved = None
                                st.success(f"✅ Successfully loaded {len(questions)} questions!")
                                st.rerun()
                            else:
                                st.error("No questions found for the provided standard and configuration")
                    else:
                        st.error("Please enter both standard external ID and config ID")
        else:
            # Question IDs input section
            st.markdown("**Enter question IDs (one per line or comma-separated):**")
            
            question_ids_input = st.text_area(
                "Question IDs",
                value=st.session_state.custom_prompt_question_ids_input,
                placeholder="Enter question IDs here...\nExample:\n7b28c510-c849-4e95-8298-5c9f603c61cf\n8c39d621-d950-5f06-9399-6da014d72d0e",
                height=150,
                key="custom_prompt_question_ids_textarea"
            )
            st.session_state.custom_prompt_question_ids_input = question_ids_input
            
            col1, col2 = st.columns([1, 4])
            with col1:
                if st.button("Load Questions", key="custom_prompt_question_ids_submit_btn", use_container_width=True):
                    if question_ids_input and question_ids_input.strip():
                        # Parse question IDs from input
                        question_ids = []
                        for line in question_ids_input.strip().split('\n'):
                            line = line.strip()
                            if line:
                                # Split by comma if comma-separated
                                ids = [id.strip() for id in line.split(',') if id.strip()]
                                question_ids.extend(ids)
                        
                        if question_ids:
                            with st.spinner("Fetching questions..."):
                                questions = get_questions_by_ids_direct(question_ids)
                                
                                if questions:
                                    st.session_state.custom_prompt_questions_data = questions
                                    st.session_state.custom_prompt_text = ''
                                    st.session_state.custom_prompt_results = None
                                    st.session_state.custom_prompt_identified_ids = []
                                    st.session_state.custom_prompt_selected_saved = None
                                    st.success(f"✅ Successfully loaded {len(questions)} questions!")
                                    st.rerun()
                                else:
                                    st.error("No questions found for the provided question IDs")
                        else:
                            st.error("Please enter valid question IDs")
                    else:
                        st.error("Please enter question IDs")
    
    # Step 2: Prompt Analysis
    elif st.session_state.custom_prompt_questions_data:
        st.subheader("Step 2: Custom Prompt Analysis")
        
        # Display input method info
        if st.session_state.custom_prompt_input_mode == 'standard':
            st.info(f"**Input Method:** Standard Name & Config ID")
            st.info(f"**Standard:** {st.session_state.custom_prompt_standard_name}")
            st.info(f"**Config ID:** {st.session_state.custom_prompt_config_id}")
        else:
            st.info(f"**Input Method:** Question IDs")
            st.info(f"**Question IDs:** {len(st.session_state.custom_prompt_question_ids_input.split())} IDs provided")
        
        st.info(f"**Total Questions Loaded:** {len(st.session_state.custom_prompt_questions_data)}")
        
        # Clear Input button at the top
        if st.button("🗑️ Clear Input & Start Over", key="custom_prompt_clear_step2_btn", use_container_width=True):
            st.session_state.custom_prompt_standard_name = ''
            st.session_state.custom_prompt_config_id = '53fc3de4-277e-11f0-85fd-0eb28d3c3f3f'
            st.session_state.custom_prompt_question_ids_input = ''
            st.session_state.custom_prompt_input_mode = 'standard'
            st.session_state.custom_prompt_questions_data = None
            st.session_state.custom_prompt_text = ''
            st.session_state.custom_prompt_results = None
            st.session_state.custom_prompt_identified_ids = []
            st.session_state.custom_prompt_selected_saved = None
            st.rerun()
        
        # Saved Prompts Section
        st.markdown("---")
        st.subheader("Saved Prompts")
        
        # Load saved prompts from session state
        saved_prompts = st.session_state.custom_prompt_saved_prompts
        
        if saved_prompts:
            st.markdown("**Select a saved prompt:**")
            prompt_names = list(saved_prompts.keys())
            selected_prompt_name = st.selectbox(
                "Choose a saved prompt:",
                prompt_names,
                key="custom_prompt_saved_selector"
            )
            
            if selected_prompt_name:
                st.session_state.custom_prompt_selected_saved = selected_prompt_name
                st.session_state.custom_prompt_text = saved_prompts[selected_prompt_name]
                st.success(f"✅ Loaded saved prompt: {selected_prompt_name}")
        
        # Custom Prompt Input
        st.markdown("---")
        st.subheader("Enter Custom Prompt")
        st.markdown("Enter your custom prompt to analyze the questions:")
        
        custom_prompt_text = st.text_area(
            "Custom Prompt:",
            value=st.session_state.custom_prompt_text,
            placeholder="Enter your custom prompt here...",
            height=200,
            key="custom_prompt_textarea"
        )
        
        st.session_state.custom_prompt_text = custom_prompt_text
        
        # Prompt Actions
        col1, col2, col3 = st.columns(3)
        
        with col1:
            if st.button("🚀 Run Prompt", key="custom_prompt_run_btn", use_container_width=True):
                if custom_prompt_text and custom_prompt_text.strip():
                    with st.spinner("Running custom prompt analysis..."):
                        # Run the prompt analysis using OpenAI
                        identified_ids = []
                        results = []
                        
                        for question in st.session_state.custom_prompt_questions_data:
                            try:
                                # Prepare the prompt with question content
                                content = json.loads(question['content'])
                                question_text = content.get('question', '')
                                
                                # Create the analysis prompt
                                analysis_prompt = f"{custom_prompt_text}\n\nQuestion: {question_text}"
                                
                                # Call OpenAI API
                                # Initialize OpenAI client with explicit configuration to avoid proxy issues
                                import httpx
                                client = openai.OpenAI(
                                    api_key=os.getenv("OPENAI_API_KEY"),
                                    base_url="https://api.openai.com/v1",
                                    http_client=httpx.Client(
                                        timeout=httpx.Timeout(30.0),
                                        limits=httpx.Limits(max_keepalive_connections=5, max_connections=10)
                                    )
                                )
                                response = client.chat.completions.create(
                                    #model="gpt-4o-mini",
                                    model="o3",
                                    messages=[
                                        {"role": "system", "content": "You are a helpful assistant that analyzes questions based on custom criteria. Respond with 'YES' if the question meets the criteria, or 'NO' if it doesn't."},
                                        {"role": "user", "content": analysis_prompt}
                                    ]
                                )
                                
                                result_text = response.choices[0].message.content.strip().upper()
                                
                                if "YES" in result_text:
                                    identified_ids.append(question['id'])
                                
                                results.append({
                                    'id': question['id'],
                                    'question': question_text,
                                    'result': result_text
                                })
                                
                            except Exception as e:
                                st.error(f"Error analyzing question {question['id']}: {str(e)}")
                                continue
                        
                        st.session_state.custom_prompt_results = results
                        st.session_state.custom_prompt_identified_ids = identified_ids
                        st.success(f"✅ Analysis complete! Found {len(identified_ids)} matching questions out of {len(st.session_state.custom_prompt_questions_data)} total.")
                        st.rerun()
                else:
                    st.error("Please enter a custom prompt")
        
        with col2:
            if st.button("💾 Save Prompt", key="custom_prompt_save_btn", use_container_width=True):
                if custom_prompt_text and custom_prompt_text.strip():
                    prompt_name = st.text_input("Enter a name for this prompt:", key="custom_prompt_save_name")
                    if prompt_name:
                        st.session_state.custom_prompt_saved_prompts[prompt_name] = custom_prompt_text
                        st.success(f"✅ Prompt saved as: {prompt_name}")
                        st.rerun()
                else:
                    st.error("Please enter a prompt to save")
        
        with col3:
            if st.button("🗑️ Clear Prompt", key="custom_prompt_clear_prompt_btn", use_container_width=True):
                st.session_state.custom_prompt_text = ''
                st.session_state.custom_prompt_selected_saved = None
                st.rerun()
        
        # Results Section
        if st.session_state.custom_prompt_results:
            st.markdown("---")
            st.subheader("Analysis Results")
            
            # Summary metrics
            total_questions = len(st.session_state.custom_prompt_questions_data)
            identified_count = len(st.session_state.custom_prompt_identified_ids)
            
            col1, col2, col3 = st.columns(3)
            with col1:
                st.metric("Total Questions", total_questions)
            with col2:
                st.metric("Identified Questions", identified_count)
            with col3:
                st.metric("Success Rate", f"{(identified_count/total_questions)*100:.1f}%" if total_questions > 0 else "0%")
            
            # View in Athena button
            if st.session_state.custom_prompt_identified_ids:
                st.markdown("---")
                st.subheader("View Identified Questions")
                
                if st.button("👁️ View in Athena", key="custom_prompt_view_athena_btn", use_container_width=True):
                    # Open all identified questions in new tabs
                    base_url = "https://app.athena.learnwith.ai/quiz-preview?contentId="
                    progress_text = st.empty()
                    progress_text.text("Opening questions in new tabs...")
                    
                    for i, qid in enumerate(st.session_state.custom_prompt_identified_ids):
                        full_url = base_url + qid
                        webbrowser.open_new_tab(full_url)
                        time.sleep(0.5)
                        progress_text.text(f"Opening question {i+1} of {len(st.session_state.custom_prompt_identified_ids)}...")
                    
                    progress_text.text("✅ All identified questions opened in new tabs!")
                    st.success(f"✅ Successfully opened {len(st.session_state.custom_prompt_identified_ids)} questions in new browser tabs!")
            
            # Download Results
            if st.session_state.custom_prompt_identified_ids:
                st.markdown("---")
                st.subheader("Download Results")
                
                # Create download content
                download_content = f"Custom Prompt Analysis Results\n"
                download_content += f"Standard: {st.session_state.custom_prompt_standard_name}\n"
                download_content += f"Config ID: {st.session_state.custom_prompt_config_id}\n"
                download_content += f"Prompt: {custom_prompt_text}\n"
                download_content += f"Total Questions: {total_questions}\n"
                download_content += f"Identified Questions: {identified_count}\n"
                download_content += f"Success Rate: {(identified_count/total_questions)*100:.1f}%\n\n"
                download_content += f"Identified Question IDs:\n"
                download_content += "\n".join(st.session_state.custom_prompt_identified_ids)
                
                st.download_button(
                    label="📥 Download Results (.txt)",
                    data=download_content,
                    file_name=f"custom_prompt_results_{st.session_state.custom_prompt_standard_name.replace('.', '_').replace('+', '_')}.txt",
                    mime="text/plain",
                    key="custom_prompt_download_btn"
                )
            
            # Detailed Results Table
            st.markdown("---")
            st.subheader("Detailed Results")
            
            # Create a DataFrame for better display
            import pandas as pd
            results_df = pd.DataFrame(st.session_state.custom_prompt_results)
            
            st.dataframe(
                results_df,
                column_config={
                    "id": "Question ID",
                    "question": "Question Text",
                    "result": "Analysis Result"
                },
                hide_index=True,
                use_container_width=True
            )
    
    # Instructions
    st.markdown("---")
    st.subheader("Instructions")
    st.markdown("""
    **How to use:**
    1. **Step 1:** Enter the standard external ID (e.g., CCSS.MATH.CONTENT.4.OA.A.1+1) and click "Load Questions"
    2. **Step 2:** Enter your custom prompt in the text area
    3. **Step 3:** Click "Run Prompt" to analyze all questions
    4. **Step 4:** Review the results and identified question IDs
    5. **Step 5:** Use "View in Athena" to open identified questions in new tabs
    6. **Step 6:** Download results as a text file
    7. **Step 7:** Save useful prompts for future use
    8. **Step 8:** Use "Clear Input & Start Over" to work with a different standard
    
    **Features:**
    - **Saved Prompts:** Save and reuse custom prompts
    - **Athena Integration:** Open identified questions directly in Athena
    - **Download Results:** Get a text file with all identified question IDs
    - **Summary Metrics:** See total questions, identified count, and success rate
    
    **Note:** The system uses GPT-4o-mini to analyze questions based on your custom prompt criteria.
    """)

# --- Target Page ---
elif st.session_state.show_target_page:
    st.title("🎯 View Target Data")
    
    # Home button
    if st.button("🏠 Home", key="home_btn_target"):
        st.session_state.show_target_page = False
        st.session_state.target_standard_name = ''
        st.session_state.target_content_type_id = ''
        st.session_state.target_data = None
        st.session_state.target_update_status = None
        st.session_state.target_edited_data = {}
        st.rerun()
    
    # Input section
    st.subheader("Enter Standard Name and Content Type")
    
    # Standard name input
    standard_name_input = st.text_input(
        "Standard Name",
        value=st.session_state.target_standard_name,
        placeholder="e.g., CCSS.MATH.CONTENT.4.NF.B.3.A+6",
        key="target_standard_input"
    )
    
    # Content type selection
    st.markdown("**Select Content Type:**")
    
    content_types = {
        "Drag and Drop": "cbd0bb0b-2507-11f0-85fd-0eb28d3c3f3f",
        "MCQ - NSB": "e67c540d-190e-11f0-b555-0eb28d3c3f3f",
        "MCQ - SB": "61c33843-190f-11f0-b555-0eb28d3c3f3f",
        "Multiselect - NSB": "297fcd70-25c3-11f0-85fd-0eb28d3c3f3f",
        "Multiselect - SB": "29a317d7-25c3-11f0-85fd-0eb28d3c3f3f",
        "Number Line- NSB": "fe61eb5b-257e-11f0-85fd-0eb28d3c3f3f",
        "Text Entry - SB": "537c4e51-2603-11f0-85fd-0eb28d3c3f3f",
        "Text Entry - NSB": "935e52a7-1a31-11f0-b555-0eb28d3c3f3f",
        "Others": "custom"
    }
    
    selected_content_type = st.radio(
        "Choose Content Type:",
        list(content_types.keys()),
        key="target_content_type_radio"
    )
    
    # Content type ID input
    if selected_content_type == "Others":
        content_type_id_input = st.text_input(
            "Content Type ID",
            value=st.session_state.target_content_type_id,
            placeholder="Enter custom content type ID...",
            key="target_content_type_custom_input"
        )
    else:
        content_type_id_input = content_types[selected_content_type]
        st.info(f"**Selected Content Type ID:** `{content_type_id_input}`")
    
    # Fetch button
    col1, col2 = st.columns([1, 1])
    with col1:
        if st.button("🔍 Fetch Target Data", key="target_fetch_btn", use_container_width=True):
            if standard_name_input and content_type_id_input:
                with st.spinner("Fetching target data..."):
                    target_data = get_target_data(standard_name_input, content_type_id_input)
                    
                    if target_data:
                        st.session_state.target_standard_name = standard_name_input
                        st.session_state.target_content_type_id = content_type_id_input
                        st.session_state.target_data = target_data
                        st.session_state.target_update_status = None
                        st.session_state.target_edited_data = {}
                        st.success("✅ Successfully fetched target data!")
                        st.rerun()
                    else:
                        st.error("No target data found for the provided standard and content type")
            else:
                st.error("Please enter both standard name and content type ID")
    
    with col2:
        if st.button("🗑️ Clear Input", key="target_clear_btn", use_container_width=True):
            st.session_state.target_standard_name = ''
            st.session_state.target_content_type_id = ''
            st.session_state.target_data = None
            st.session_state.target_update_status = None
            st.session_state.target_edited_data = {}
            st.rerun()
    
    # Display target data
    if st.session_state.target_data:
        st.markdown("---")
        st.subheader("Target Data Summary")
        
        # Layout: Summary on left, data boxes on right
        left_col, right_col = st.columns([1, 2])
        
        with left_col:
            st.markdown("**Summary Information:**")
            st.info(f"**Standard Name:** {st.session_state.target_standard_name}")
            st.info(f"**Standard ID:** {st.session_state.target_data.get('standard_id', 'N/A')}")
            st.info(f"**Content Type ID:** {st.session_state.target_content_type_id}")
        
        with right_col:
            st.markdown("**Target Data Details:**")
            
            # First row of boxes
            col1, col2, col3, col4, col5 = st.columns(5)
            
            with col1:
                st.markdown(
                    f"""
                    <div style="background-color: #e8f4fd; padding: 10px; border-radius: 5px; border-left: 4px solid #2196F3;">
                        <h4 style="margin: 0; color: #1976D2;">Target Quantity</h4>
                        <p style="margin: 5px 0 0 0; font-size: 18px; font-weight: bold;">{st.session_state.target_data.get('target_quantity', 'N/A')}</p>
                    </div>
                    """,
                    unsafe_allow_html=True
                )
            
            with col2:
                st.markdown(
                    f"""
                    <div style="background-color: #f3e5f5; padding: 10px; border-radius: 5px; border-left: 4px solid #9C27B0;">
                        <h4 style="margin: 0; color: #7B1FA2;">Actual Quantity</h4>
                        <p style="margin: 5px 0 0 0; font-size: 18px; font-weight: bold;">{st.session_state.target_data.get('actual_quantity', 'N/A')}</p>
                    </div>
                    """,
                    unsafe_allow_html=True
                )
            
            with col3:
                st.markdown(
                    f"""
                    <div style="background-color: #e8f5e8; padding: 10px; border-radius: 5px; border-left: 4px solid #4CAF50;">
                        <h4 style="margin: 0; color: #388E3C;">Order Number</h4>
                        <p style="margin: 5px 0 0 0; font-size: 18px; font-weight: bold;">{st.session_state.target_data.get('order_number', 'N/A')}</p>
                    </div>
                    """,
                    unsafe_allow_html=True
                )
            
            with col4:
                st.markdown(
                    f"""
                    <div style="background-color: #fff3e0; padding: 10px; border-radius: 5px; border-left: 4px solid #FF9800;">
                        <h4 style="margin: 0; color: #F57C00;">Last Attempt</h4>
                        <p style="margin: 5px 0 0 0; font-size: 14px;">{st.session_state.target_data.get('last_attempt_on', 'N/A')}</p>
                    </div>
                    """,
                    unsafe_allow_html=True
                )
            
            with col5:
                st.markdown(
                    f"""
                    <div style="background-color: #fce4ec; padding: 10px; border-radius: 5px; border-left: 4px solid #E91E63;">
                        <h4 style="margin: 0; color: #C2185B;">Last Modified</h4>
                        <p style="margin: 5px 0 0 0; font-size: 14px;">{st.session_state.target_data.get('last_modified_on', 'N/A')}</p>
                    </div>
                    """,
                    unsafe_allow_html=True
                )
            
            # Second row of boxes
            st.markdown("<br>", unsafe_allow_html=True)
            col6, col7, col8, col9, col10 = st.columns(5)
            
            with col6:
                is_active = st.session_state.target_data.get('is_active', 'N/A')
                active_color = "#4CAF50" if is_active == 1 else "#F44336"
                active_bg = "#e8f5e8" if is_active == 1 else "#ffebee"
                active_text = "Active" if is_active == 1 else "Inactive"
                
                st.markdown(
                    f"""
                    <div style="background-color: {active_bg}; padding: 10px; border-radius: 5px; border-left: 4px solid {active_color};">
                        <h4 style="margin: 0; color: {active_color};">Is Active</h4>
                        <p style="margin: 5px 0 0 0; font-size: 18px; font-weight: bold;">{active_text}</p>
                    </div>
                    """,
                    unsafe_allow_html=True
                )
            
            with col7:
                st.markdown(
                    f"""
                    <div style="background-color: #f1f8e9; padding: 10px; border-radius: 5px; border-left: 4px solid #8BC34A;">
                        <h4 style="margin: 0; color: #689F38;">Deactivation Reason</h4>
                        <p style="margin: 5px 0 0 0; font-size: 14px;">{st.session_state.target_data.get('deactivation_reason', 'N/A')}</p>
                    </div>
                    """,
                    unsafe_allow_html=True
                )
            
            with col8:
                st.markdown(
                    f"""
                    <div style="background-color: #e0f2f1; padding: 10px; border-radius: 5px; border-left: 4px solid #009688;">
                        <h4 style="margin: 0; color: #00695C;">Failed Attempts</h4>
                        <p style="margin: 5px 0 0 0; font-size: 18px; font-weight: bold;">{st.session_state.target_data.get('failed_attempts', 'N/A')}</p>
                    </div>
                    """,
                    unsafe_allow_html=True
                )
            
            with col9:
                st.markdown(
                    f"""
                    <div style="background-color: #e3f2fd; padding: 10px; border-radius: 5px; border-left: 4px solid #03A9F4;">
                        <h4 style="margin: 0; color: #0277BD;">Max Failed Attempts</h4>
                        <p style="margin: 5px 0 0 0; font-size: 18px; font-weight: bold;">{st.session_state.target_data.get('max_failed_attempts', 'N/A')}</p>
                    </div>
                    """,
                    unsafe_allow_html=True
                )
            
            with col10:
                st.markdown(
                    f"""
                    <div style="background-color: #fafafa; padding: 10px; border-radius: 5px; border-left: 4px solid #9E9E9E;">
                        <h4 style="margin: 0; color: #616161;">Success/Failure</h4>
                        <p style="margin: 5px 0 0 0; font-size: 12px;"><strong>Last Success:</strong><br>{st.session_state.target_data.get('last_success_on', 'N/A')}</p>
                        <p style="margin: 5px 0 0 0; font-size: 12px;"><strong>Last Failure:</strong><br>{st.session_state.target_data.get('last_failure_on', 'N/A')}</p>
                    </div>
                    """,
                    unsafe_allow_html=True
                )
        
        # Update section
        st.markdown("---")
        st.subheader("Update the Fields")
        st.markdown("Enter new values for the fields you want to update (leave empty to keep current values):")
        
        # Update form
        with st.form("target_update_form"):
            col1, col2 = st.columns(2)
            
            with col1:
                new_target_quantity = st.number_input(
                    "Target Quantity",
                    value=st.session_state.target_data.get('target_quantity', 0),
                    min_value=0,
                    key="target_update_quantity"
                )
                
                new_is_active = st.selectbox(
                    "Is Active",
                    options=[(1, "Active"), (0, "Inactive")],
                    index=0 if st.session_state.target_data.get('is_active', 1) == 1 else 1,
                    format_func=lambda x: x[1],
                    key="target_update_active"
                )
                
                new_deactivation_reason = st.text_input(
                    "Deactivation Reason",
                    value=st.session_state.target_data.get('deactivation_reason', ''),
                    key="target_update_deactivation"
                )
            
            with col2:
                new_failed_attempts = st.number_input(
                    "Failed Attempts",
                    value=st.session_state.target_data.get('failed_attempts', 0),
                    min_value=0,
                    key="target_update_failed"
                )
                
                new_max_failed_attempts = st.number_input(
                    "Max Failed Attempts",
                    value=st.session_state.target_data.get('max_failed_attempts', 0),
                    min_value=0,
                    key="target_update_max_failed"
                )
            
            update_btn = st.form_submit_button("💾 Update Target Data", use_container_width=True)
        
        # Handle update
        if update_btn:
            try:
                with st.spinner("Updating target data..."):
                    # Only update fields that have changed
                    update_params = {}
                    
                    if new_target_quantity != st.session_state.target_data.get('target_quantity'):
                        update_params['target_quantity'] = new_target_quantity
                    
                    if new_is_active[0] != st.session_state.target_data.get('is_active'):
                        update_params['is_active'] = new_is_active[0]
                    
                    if new_deactivation_reason != st.session_state.target_data.get('deactivation_reason'):
                        update_params['deactivation_reason'] = new_deactivation_reason
                    
                    if new_failed_attempts != st.session_state.target_data.get('failed_attempts'):
                        update_params['failed_attempts'] = new_failed_attempts
                    
                    if new_max_failed_attempts != st.session_state.target_data.get('max_failed_attempts'):
                        update_params['max_failed_attempts'] = new_max_failed_attempts
                    
                    if update_params:
                        rows_updated = update_target_data(
                            st.session_state.target_standard_name,
                            st.session_state.target_content_type_id,
                            **update_params
                        )
                        
                        if rows_updated > 0:
                            st.session_state.target_update_status = f"✅ Successfully updated {len(update_params)} field(s)!"
                            
                            # Refresh the data
                            st.session_state.target_data = get_target_data(
                                st.session_state.target_standard_name,
                                st.session_state.target_content_type_id
                            )
                            
                            st.success(st.session_state.target_update_status)
                            st.rerun()
                        else:
                            st.error("❌ Failed to update target data")
                    else:
                        st.info("ℹ️ No changes detected. All values are the same as current data.")
                        
            except Exception as e:
                st.error(f"❌ Error updating target data: {str(e)}")
        
        # Show update status
        if st.session_state.target_update_status:
            st.info(st.session_state.target_update_status)
    
    # Instructions
    st.markdown("---")
    st.subheader("Instructions")
    st.markdown("""
    **How to use:**
    1. **Enter Standard Name:** Input the standard external ID (e.g., CCSS.MATH.CONTENT.4.NF.B.3.A+6)
    2. **Select Content Type:** Choose from the predefined content types or select "Others" to enter a custom ID
    3. **Fetch Data:** Click "Fetch Target Data" to retrieve the current target information
    4. **Review Data:** View the current target data in the colored boxes
    5. **Update Fields:** Modify the values you want to change and click "Update Target Data"
    6. **Clear Input:** Use "Clear Input" to start over with new data
    
    **Note:** Only fields that have changed will be updated. Empty fields will retain their current values.
    """)

# --- Prompts Page ---
elif st.session_state.show_prompts_page:
    st.title("📝 Langfuse Prompts")
    
    # Home button
    if st.button("🏠 Home", key="home_btn_prompts"):
        st.session_state.show_prompts_page = False
        st.session_state.langfuse_prompts = []
        st.session_state.prompt_search_query = ''
        st.session_state.selected_prompt_data = None
        st.rerun()
    
    # Langfuse Configuration Section
    st.markdown("---")
    st.subheader("🔧 Langfuse Configuration")
    st.info("""
    **Configuration Required:** Please set the following environment variables or update the configuration in the code:
    - `LANGFUSE_SECRET_KEY`: Your Langfuse secret key
    - `LANGFUSE_PUBLIC_KEY`: Your Langfuse public key  
    - `LANGFUSE_HOST`: Your Langfuse host URL (default: https://cloud.langfuse.com)
    """)
    
    # Show current configuration (masked)
    col1, col2, col3 = st.columns(3)
    with col1:
        secret_key = LANGFUSE_CONFIG['secret_key']
        secret_key_display = secret_key[:8] + "..." if secret_key and len(secret_key) > 8 and secret_key != "your_secret_key_here" else "Not set"
        st.metric("Secret Key", secret_key_display)
    with col2:
        public_key = LANGFUSE_CONFIG['public_key']
        public_key_display = public_key[:8] + "..." if public_key and len(public_key) > 8 and public_key != "your_public_key_here" else "Not set"
        st.metric("Public Key", public_key_display)
    with col3:
        st.metric("Host", LANGFUSE_CONFIG['host'])
    
    # Fetch Prompts Button
    st.markdown("---")
    st.subheader("📥 Fetch Prompts from Langfuse")
    
    if st.button("🔄 Fetch Prompts", key="fetch_prompts_btn", use_container_width=True):
        with st.spinner("Fetching prompts from Langfuse..."):
            prompts = get_langfuse_prompts()
            if prompts:
                st.session_state.langfuse_prompts = prompts
                st.success(f"✅ Successfully fetched {len(prompts)} prompts from Langfuse!")
            else:
                st.error("❌ Failed to fetch prompts. Please check your Langfuse configuration.")
        st.rerun()
    
    # Search and Display Section
    if st.session_state.langfuse_prompts:
        st.markdown("---")
        st.subheader("🔍 Search and Browse Prompts")
        
        # Search bar
        search_query = st.text_input(
            "Search prompts by name or type:",
            value=st.session_state.prompt_search_query,
            placeholder="Enter search term...",
            key="prompt_search_input"
        )
        
        # Update session state
        st.session_state.prompt_search_query = search_query
        
        # Filter prompts based on search query
        filtered_prompts = st.session_state.langfuse_prompts
        if search_query:
            filtered_prompts = [
                prompt for prompt in st.session_state.langfuse_prompts
                if search_query.lower() in prompt.get('name', '').lower() or
                   search_query.lower() in prompt.get('type', '').lower() or
                   search_query.lower() in str(prompt.get('tags', [])).lower()
            ]
        
        # Display prompts count
        st.info(f"**Found {len(filtered_prompts)} prompt(s)**")
        
        # Display prompts in a dropdown
        if filtered_prompts:
            prompt_names = [prompt.get('name', f"Unnamed Prompt ({prompt.get('id', 'N/A')})") for prompt in filtered_prompts]
            selected_prompt_name = st.selectbox(
                "Select a prompt to view:",
                prompt_names,
                key="prompt_selector"
            )
            
            # Get the selected prompt data
            selected_prompt = next((p for p in filtered_prompts if p.get('name', f"Unnamed Prompt ({p.get('id', 'N/A')})") == selected_prompt_name), None)
            
            if selected_prompt:
                st.session_state.selected_prompt_data = selected_prompt
                
                # Display prompt details
                st.markdown("---")
                st.subheader("📋 Prompt Details")
                
                # Prompt information
                col1, col2 = st.columns([2, 1])
                with col1:
                    st.markdown(f"**Name:** {selected_prompt.get('name', 'N/A')}")
                    st.markdown(f"**ID:** `{selected_prompt.get('id', 'N/A')}`")
                    st.markdown(f"**Type:** {selected_prompt.get('type', 'N/A')}")
                    st.markdown(f"**Created:** {selected_prompt.get('created_at', 'N/A')}")
                    st.markdown(f"**Updated:** {selected_prompt.get('updated_at', 'N/A')}")
                    
                    # Tags
                    tags = selected_prompt.get('tags', [])
                    if tags:
                        st.markdown("**Tags:**")
                        for tag in tags:
                            st.markdown(f"- `{tag}`")
                
                with col2:
                    # Download button
                    download_data = download_prompt_as_txt(selected_prompt)
                    filename = f"prompt_{selected_prompt.get('name', 'unnamed').replace(' ', '_').replace('/', '_')}.txt"
                    st.download_button(
                        label="📥 Download Prompt",
                        data=download_data,
                        file_name=filename,
                        mime="text/plain",
                        key="download_prompt_btn"
                    )
                
                # Prompt content
                st.markdown("---")
                st.subheader("📝 Prompt Content")
                
                prompt_content = selected_prompt.get('prompt', 'No content available')
                st.text_area(
                    "Prompt Content:",
                    value=prompt_content,
                    height=300,
                    key="prompt_content_display",
                    disabled=True
                )
                
                # Metadata (if available)
                metadata = selected_prompt.get('metadata', {})
                if metadata:
                    st.markdown("---")
                    st.subheader("📊 Metadata")
                    st.json(metadata)
        else:
            st.warning("No prompts found matching your search criteria.")
    
    # Instructions
    st.markdown("---")
    st.subheader("Instructions")
    st.markdown("""
    **How to use:**
    1. **Configure Langfuse:** Set your Langfuse credentials in the environment variables
    2. **Fetch Prompts:** Click "Fetch Prompts" to retrieve all prompts from Langfuse
    3. **Search:** Use the search bar to filter prompts by name, type, or tags
    4. **Browse:** Select a prompt from the dropdown to view its details
    5. **Download:** Click the download button to save the prompt as a text file
    
    **Note:** Make sure your Langfuse configuration is correct before fetching prompts.
    """)

# --- ViewQs Page ---
elif st.session_state.get('show_viewqs_page', False):
    st.title("🔍 View Questions by Standard & Type")
    # Home button
    if st.button("🏠 Home", key="home_btn_viewqs"):
        for key in [
            'show_viewqs_page', 'viewqs_type', 'viewqs_summary', 'viewqs_standard_details'
        ]:
            if key in st.session_state:
                del st.session_state[key]
        st.rerun()
    # Show Standard Name and External ID
    external_id = st.session_state.get('searched_external_id', '')
    if not external_id:
        st.warning("No standard selected. Please go back and enter a standard external ID.")
        st.stop()
    # Fetch standard details for display
    if 'viewqs_standard_details' not in st.session_state:
        try:
            details = get_standard_details_by_external_id(external_id)
            st.session_state['viewqs_standard_details'] = details
        except Exception as e:
            st.session_state['viewqs_standard_details'] = []
    details = st.session_state['viewqs_standard_details']
    standard_name = details[0]['standard_description'] if details and 'standard_description' in details[0] else ''
    st.info(f"**Standard Name:** {standard_name}")
    st.info(f"**Standard External ID:** `{external_id}`")
    st.markdown("---")
    # New question type radio options
    type_options = [
        ("Multiselect", "Multi Select Question"),
        ("MCQ", "MCQ"),
        ("Text Entry", "Text Entry Question"),
        ("Drag and Drop", "Drag and Drop Question"),
        ("Numberline", "Number Line Question")
    ]
    type_labels = [x[0] for x in type_options]
    default_idx = 0
    selected_idx = st.session_state.get('viewqs_type', default_idx)
    selected = st.radio("Select Question Type:", type_labels, index=selected_idx, key="viewqs_type_radio")
    st.session_state['viewqs_type'] = type_labels.index(selected)
    question_type = type_options[type_labels.index(selected)][1]
    st.markdown("---")
    # Summarize button
    col_left, col_right = st.columns([2,3])
    with col_left:
        if st.button("Summarize", key="viewqs_summarize_btn"):
            # Fetch difficulty summary for this standard and type
            try:
                # Need the standard_id for fetch_difficulty_stats
                standard_id = details[0]['standard_id'] if details else None
                if standard_id:
                    summary = fetch_difficulty_stats(standard_id, question_type)
                    st.session_state['viewqs_summary'] = summary[0] if summary else None
                    if not summary:
                        st.warning("No data found for this standard and question type.")
                else:
                    st.error("Could not determine standard ID.")
            except Exception as e:
                st.error(f"Error fetching summary: {str(e)}")
    with col_right:
        if st.session_state.get('viewqs_summary'):
            s = st.session_state['viewqs_summary']
            total = (s.get('Easy', 0) or 0) + (s.get('Medium', 0) or 0) + (s.get('Hard', 0) or 0)
            # Show summary in colored boxes like Target page, with Total block
            st.markdown("**Question Data Details:**")
            box_html = f'''
            <div style="display: flex; flex-wrap: wrap; gap: 16px;">
                <div style="flex:1; min-width:180px; background:#e8f4fd; padding: 16px; border-radius: 8px; border-left: 4px solid #2196F3;">
                    <h4 style="margin: 0; color: #1976D2;">Standard ID</h4>
                    <p style="margin: 5px 0 0 0; font-size: 18px; font-weight: bold;">{s['standard_id']}</p>
                </div>
                <div style="flex:1; min-width:180px; background:#ede7f6; padding: 16px; border-radius: 8px; border-left: 4px solid #7C4DFF;">
                    <h4 style="margin: 0; color: #7B1FA2;">Standard Name</h4>
                    <p style="margin: 5px 0 0 0; font-size: 18px; font-weight: bold;">{s['standards_external_id']}</p>
                </div>
                <div style="flex:1; min-width:180px; background:#e8f5e9; padding: 16px; border-radius: 8px; border-left: 4px solid #4CAF50;">
                    <h4 style="margin: 0; color: #388E3C;">Easy</h4>
                    <p style="margin: 5px 0 0 0; font-size: 18px; font-weight: bold;">{s['Easy']}</p>
                </div>
                <div style="flex:1; min-width:180px; background:#fff3e0; padding: 16px; border-radius: 8px; border-left: 4px solid #FF9800;">
                    <h4 style="margin: 0; color: #F57C00;">Medium</h4>
                    <p style="margin: 5px 0 0 0; font-size: 18px; font-weight: bold;">{s['Medium']}</p>
                </div>
                <div style="flex:1; min-width:180px; background:#fce4ec; padding: 16px; border-radius: 8px; border-left: 4px solid #E91E63;">
                    <h4 style="margin: 0; color: #C2185B;">Hard</h4>
                    <p style="margin: 5px 0 0 0; font-size: 18px; font-weight: bold;">{s['Hard']}</p>
                </div>
                <div style="flex:1; min-width:180px; background:#e3f2fd; padding: 16px; border-radius: 8px; border-left: 4px solid #0288D1;">
                    <h4 style="margin: 0; color: #01579B;">Total Questions</h4>
                    <p style="margin: 5px 0 0 0; font-size: 18px; font-weight: bold;">{total}</p>
                </div>
            </div>
            '''
            st.markdown(box_html, unsafe_allow_html=True)
    st.markdown("---")
    if st.button("🏠 Go Back Home", key="viewqs_gobackhome"):
        for key in [
            'show_viewqs_page', 'viewqs_type', 'viewqs_summary', 'viewqs_standard_details'
        ]:
            if key in st.session_state:
                del st.session_state[key]
        st.rerun()

# --- Quotes Page ---
elif st.session_state.get('show_quotes_page', False):
    st.title("💬 Quotes Utility")
    # Home button
    if st.button("🏠 Home", key="home_btn_quotes"):
        st.session_state.show_quotes_page = False
        st.session_state.quotes_ids_input = ''
        st.session_state.quotes_output = ''
        st.rerun()
    st.subheader("Step 1: Enter Question IDs")
    st.markdown("Enter one or more question IDs (one per line, comma, or space separated):")
    quotes_ids_input = st.text_area(
        "Question IDs",
        value=st.session_state.quotes_ids_input,
        placeholder="Enter IDs here...\nExample:\nb6f3c0f4-db2f-4797-a78c-8d1828163cd9\nba6cced7-748b-416f-b4f0-f115cfdaf54e\nd24863d7-de38-44b1-8876-249acc91cca0",
        height=150,
        key="quotes_ids_textarea"
    )
    st.session_state.quotes_ids_input = quotes_ids_input
    col1, col2 = st.columns([1, 1])
    with col1:
        if st.button("✨ Create Quote", key="quotes_create_btn", use_container_width=True):
            if quotes_ids_input and quotes_ids_input.strip():
                import re
                ids = [id.strip() for id in re.split(r'[\s,]+', quotes_ids_input) if id.strip()]
                if ids:
                    output = ','.join([f"'{id}'" for id in ids])
                    st.session_state.quotes_output = output
                else:
                    st.session_state.quotes_output = ''
                    st.error("Please enter at least one valid question ID")
            else:
                st.session_state.quotes_output = ''
                st.error("Please enter question IDs")
    with col2:
        if st.button("🗑️ Clear Input", key="quotes_clear_btn", use_container_width=True):
            st.session_state.quotes_ids_input = ''
            st.session_state.quotes_output = ''
            st.rerun()
    if st.session_state.quotes_output:
        st.markdown("---")
        st.subheader("Output")
        st.code(st.session_state.quotes_output, language=None)
        col_out1, col_out2, col_out3 = st.columns([1, 1, 1])
        with col_out1:
            st.button("📋 Copy Output", key="quotes_copy_btn", on_click=lambda: st.session_state.update({'quotes_output': st.session_state.quotes_output}), help="Copy output to clipboard (use the copy icon in the code box)")
        with col_out2:
            show_sql = st.session_state.get('quotes_show_sql', False)
            if st.button("🛠️ ShowSQL", key="quotes_show_sql_btn", use_container_width=True):
                st.session_state['quotes_show_sql'] = not show_sql
        with col_out3:
            show_equivalence = st.session_state.get('quotes_show_equivalence', False)
            if st.button("🔗 ShowEquivalence", key="quotes_show_equivalence_btn", use_container_width=True):
                st.session_state['quotes_show_equivalence'] = not show_equivalence
        st.info("Use the copy icon in the code box to copy the output.")
        # Show SQL JSON if toggled
        if st.session_state.get('quotes_show_sql', False):
            sql_json = {
                "content_ids": [],
                "update_type": "sql_update",
                "content_type_id": "",
                "max_workers": 1,
                "dry_run": False,
                "sql_statement": f"UPDATE alphacoachbot.content_gen_generated_content SET status = 'inactive' WHERE id IN ({st.session_state.quotes_output} );"
            }
            import json
            st.text_area("SQL Update JSON", value=json.dumps(sql_json, indent=4), height=180, key="quotes_sql_textarea")
        # Show Equivalence SQL if toggled
        if st.session_state.get('quotes_show_equivalence', False):
            # Parse the question IDs from the output
            import re
            question_ids = re.findall(r"'([^']+)'", st.session_state.quotes_output)
            # Create a single INSERT statement with all question IDs
            values_clause = ", ".join([f"(uuid(), CURRENT_TIMESTAMP, CURRENT_TIMESTAMP, '{question_id}', 'math_equivalence', 'full')" for question_id in question_ids])
            equivalence_sql = f"INSERT INTO alphacoachbot.content_gen_generated_content_attributes (`id`, `created_on`, `last_modified_on`, `generated_content_id`, `attribute_name`, `attribute_value`) VALUES {values_clause};"
            
            # Create the lambda JSON format
            equivalence_json = {
                "content_ids": [],
                "update_type": "sql_update",
                "content_type_id": "",
                "max_workers": 1,
                "dry_run": False,
                "sql_statement": equivalence_sql
            }
            import json
            st.text_area("Equivalence Update JSON", value=json.dumps(equivalence_json, indent=4), height=200, key="quotes_equivalence_textarea")
    st.markdown("---")
    st.markdown("""
    **How to use:**\n
    1. **Step 1:** Enter question IDs (one per line, comma, or space separated)\n    2. **Step 2:** Click 'Create Quote' to generate the output\n    3. **Step 3:** Use the copy icon to copy the output for use in SQL or other tools\n    4. **Step 4:** Use 'Clear Input' to start over\n    """)