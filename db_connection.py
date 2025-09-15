# db_connection.py
import mysql.connector
from typing import List

def connect_to_db():
    from config import get_db_config
    db_config = get_db_config()

    connection = mysql.connector.connect(**db_config)
    return connection

def fetch_all_questions(standard_id, question_type):
    connection = connect_to_db()
    cursor = connection.cursor(dictionary=True)

    query = """
        SELECT
            t2.id AS id,
            t2.content AS content
        FROM
            alphacoachbot.content_gen_generated_content AS t2
        JOIN
            alphacoachbot.content_gen_content_generator_configs AS t3
        ON
            t2.content_generator_config_id = t3.id
        JOIN
            alphacoachbot.content_gen_content_types AS t4
        ON
            t3.content_type_id = t4.id
        WHERE
            t2.standard_id = %s
            AND t2.status = 'active'
            AND t4.external_id = %s
    """
    cursor.execute(query, (standard_id, question_type))
    rows = cursor.fetchall()
    cursor.close()
    connection.close()

    return rows

def fetch_difficulty_stats(standard_id, question_type):
    connection = connect_to_db()
    cursor = connection.cursor(dictionary=True)

    query = """
        SELECT
            t2.standard_id,
            t5.external_id AS standards_external_id,
            COUNT(CASE WHEN t1.attribute_value = 'easy' THEN t1.generated_content_id END) AS Easy,
            COUNT(CASE WHEN t1.attribute_value = 'medium' THEN t1.generated_content_id END) AS Medium,
            COUNT(CASE WHEN t1.attribute_value = 'hard' THEN t1.generated_content_id END) AS Hard
        FROM
            alphacoachbot.content_gen_generated_content_attributes AS t1
        JOIN
            alphacoachbot.content_gen_generated_content AS t2
        ON
            t1.generated_content_id = t2.id
        JOIN
            alphacoachbot.content_gen_content_generator_configs AS t3
        ON
            t2.content_generator_config_id = t3.id
        JOIN
            alphacoachbot.content_gen_content_types AS t4
        ON
            t3.content_type_id = t4.id
        JOIN
            alphacoachbot.standards AS t5
        ON
            t2.standard_id = t5.id
        WHERE
            t2.standard_id = %s
            AND t2.status = 'active'
            AND t1.attribute_name = 'difficulty'
            AND t1.attribute_value IN ('easy','medium', 'hard')
            AND t4.external_id = %s
        GROUP BY
            t2.standard_id,
            t5.external_id
        ORDER BY
            t2.standard_id
    """
    cursor.execute(query, (standard_id, question_type))
    rows = cursor.fetchall()
    cursor.close()
    connection.close()

    return rows

def fetch_standard_attributes(standard_id):
    connection = connect_to_db()
    cursor = connection.cursor(dictionary=True)

    query = """
        SELECT
            s.id AS standard_id,
            s.external_id AS standard_external_id,
            s.description AS standard_description,
            eat.type AS attribute_type,
            ea.id,
            ea.external_id AS attribute_external_id,
            ea.value AS attribute_value,
            ea.properties AS attribute_properties,
            COALESCE(
                JSON_ARRAYAGG(
                    JSON_OBJECT(
                        'type', eat2.type,
                        'id', ea2.id,
                        'external_id', ea2.external_id,
                        'value', ea2.value,
                        'properties', ea2.properties
                    )
                ),
                JSON_ARRAY()
            ) AS attached_attributes
        FROM standards AS s
        JOIN content_gen_standard_attribute_mappings AS sam
            ON sam.standard_id = s.id
        JOIN content_gen_extended_attributes AS ea
            ON ea.id = sam.attribute_id
            AND ea.use_in_content_generation = 1
        JOIN content_gen_extended_attribute_types AS eat
            ON eat.id = ea.type_id
        LEFT JOIN content_gen_extended_attribute_mappings AS cam
            ON cam.from_attribute_id = ea.id
        LEFT JOIN content_gen_extended_attributes AS ea2
            ON ea2.id = cam.to_attribute_id
            AND ea2.use_in_content_generation = 1
        LEFT JOIN content_gen_extended_attribute_types AS eat2
            ON eat2.id = ea2.type_id
        WHERE
            s.id = %s
            AND s.is_active = 1
        GROUP BY
            s.external_id,
            eat.type,
            ea.external_id,
            ea.value,
            ea.properties
    """
    cursor.execute(query, (standard_id,))
    rows = cursor.fetchall()
    cursor.close()
    connection.close()

    return rows

def fetch_external_ids_by_question_type(question_type, grade=None):
    connection = connect_to_db()
    cursor = connection.cursor(dictionary=True)

    # Default to grade 4 if no grade is specified (maintaining backward compatibility)
    if grade is None:
        grade = 4
    
    query = """
        SELECT DISTINCT s.external_id, s.id as standard_id
        FROM content_gen_quantity_targets qt
        JOIN standards s ON qt.standard_id = s.id
        JOIN content_gen_content_types ct ON qt.content_type_id = ct.id
        WHERE ct.external_id = %s
        AND s.external_id LIKE %s
        ORDER BY s.external_id
    """
    
    # Create the grade filter pattern
    grade_pattern = f'CCSS.MATH.CONTENT.{grade}%%'
    
    cursor.execute(query, (question_type, grade_pattern))
    rows = cursor.fetchall()
    cursor.close()
    connection.close()

    return rows

def fetch_question_difficulties(standard_id, question_type):
    """Fetch difficulties for questions of a given standard and type."""
    connection = connect_to_db()
    cursor = connection.cursor(dictionary=True)

    try:
        query = """
            SELECT
                t2.id as generated_content_id,
                t1.attribute_value as difficulty
            FROM
                alphacoachbot.content_gen_generated_content_attributes AS t1
            JOIN
                alphacoachbot.content_gen_generated_content AS t2
            ON
                t1.generated_content_id = t2.id
            JOIN
                alphacoachbot.content_gen_content_generator_configs AS t3
            ON
                t2.content_generator_config_id = t3.id
            JOIN
                alphacoachbot.content_gen_content_types AS t4
            ON
                t3.content_type_id = t4.id
            WHERE
                t2.standard_id = %s
                AND t4.external_id = %s
                AND t2.status = 'active'
                AND t1.attribute_name = 'difficulty'
        """
        cursor.execute(query, (standard_id, question_type))
        rows = cursor.fetchall()
        
        # Convert to dictionary for easier lookup
        difficulties = {row['generated_content_id']: row['difficulty'] for row in rows}
        print(f"Fetched difficulties: {difficulties}")  # Debug print
        return difficulties
    except Exception as e:
        print(f"Error in fetch_question_difficulties: {str(e)}")
        return {}
    finally:
        cursor.close()
        connection.close()

def fetch_questions_by_ids(question_ids):
    """Fetch questions by their IDs."""
    if not question_ids:
        return []
        
    connection = connect_to_db()
    cursor = connection.cursor(dictionary=True)

    try:
        # Format the IDs for the IN clause
        placeholders = ', '.join(['%s'] * len(question_ids))
        query = f"""
            SELECT
                t2.id AS id,
                t2.content AS content,
                t2.standard_id,
                t3.content_type_id
            FROM
                alphacoachbot.content_gen_generated_content AS t2
            JOIN
                alphacoachbot.content_gen_content_generator_configs AS t3
            ON
                t2.content_generator_config_id = t3.id
            WHERE
                t2.id IN ({placeholders})
                AND t2.status = 'active'
        """
        cursor.execute(query, question_ids)
        rows = cursor.fetchall()
        return rows
    except Exception as e:
        print(f"Error in fetch_questions_by_ids: {str(e)}")
        return []
    finally:
        cursor.close()
        connection.close()

def get_question_type_for_id(question_id):
    """Get question type for a given question ID."""
    if not question_id:
        return None
        
    connection = connect_to_db()
    cursor = connection.cursor(dictionary=True)

    try:
        query = """
            SELECT
                t4.external_id AS question_type
            FROM
                alphacoachbot.content_gen_generated_content AS t2
            JOIN
                alphacoachbot.content_gen_content_generator_configs AS t3
            ON
                t2.content_generator_config_id = t3.id
            JOIN
                alphacoachbot.content_gen_content_types AS t4
            ON
                t3.content_type_id = t4.id
            WHERE
                t2.id = %s
        """
        cursor.execute(query, (question_id,))
        result = cursor.fetchone()
        return result['question_type'] if result else None
    except Exception as e:
        print(f"Error in get_question_type_for_id: {str(e)}")
        return None
    finally:
        cursor.close()
        connection.close()

def fetch_difficulties_by_question_ids(question_ids):
    """Fetch difficulties for a list of question IDs."""
    if not question_ids:
        return {}
    connection = connect_to_db()
    cursor = connection.cursor(dictionary=True)
    try:
        placeholders = ', '.join(['%s'] * len(question_ids))
        query = f"""
            SELECT
                t1.generated_content_id,
                t1.attribute_value as difficulty
            FROM
                alphacoachbot.content_gen_generated_content_attributes AS t1
            WHERE
                t1.generated_content_id IN ({placeholders})
                AND t1.attribute_name = 'difficulty'
        """
        cursor.execute(query, question_ids)
        rows = cursor.fetchall()
        return {row['generated_content_id']: row['difficulty'] for row in rows}
    except Exception as e:
        print(f"Error in fetch_difficulties_by_question_ids: {str(e)}")
        return {}
    finally:
        cursor.close()
        connection.close()

def deactivate_questions_by_ids(question_ids):
    """Deactivate (set status to 'inactive') for a list of generation IDs."""
    if not question_ids:
        return 0
    connection = connect_to_db()
    cursor = connection.cursor()
    try:
        placeholders = ', '.join(['%s'] * len(question_ids))
        query = f"""
            UPDATE alphacoachbot.content_gen_generated_content
            SET status = 'inactive'
            WHERE id IN ({placeholders})
        """
        cursor.execute(query, question_ids)
        connection.commit()
        return cursor.rowcount
    except Exception as e:
        print(f"Error in deactivate_questions_by_ids: {str(e)}")
        return 0
    finally:
        cursor.close()
        connection.close()

def activate_questions_by_ids(question_ids):
    """Activate (set status to 'active') for a list of generation IDs."""
    if not question_ids:
        return 0
    connection = connect_to_db()
    cursor = connection.cursor()
    try:
        placeholders = ', '.join(['%s'] * len(question_ids))
        query = f"""
            UPDATE alphacoachbot.content_gen_generated_content
            SET status = 'active'
            WHERE id IN ({placeholders})
        """
        cursor.execute(query, question_ids)
        connection.commit()
        return cursor.rowcount
    except Exception as e:
        print(f"Error in activate_questions_by_ids: {str(e)}")
        return 0
    finally:
        cursor.close()
        connection.close()

def fetch_difficulty_table_summary(question_type, standard_ids):
    """Fetch difficulty summary for a question type and list of standard IDs."""
    if not standard_ids:
        return []
    connection = connect_to_db()
    cursor = connection.cursor(dictionary=True)
    try:
        placeholders = ', '.join(['%s'] * len(standard_ids))
        query = f"""
            SELECT
                t2.standard_id,
                t5.external_id AS standards_external_id,
                COUNT(CASE WHEN t1.attribute_value = 'easy' THEN t1.generated_content_id END) AS Easy,
                COUNT(CASE WHEN t1.attribute_value = 'medium' THEN t1.generated_content_id END) AS Medium,
                COUNT(CASE WHEN t1.attribute_value = 'hard' THEN t1.generated_content_id END) AS Hard
            FROM
                alphacoachbot.content_gen_generated_content_attributes AS t1
            JOIN
                alphacoachbot.content_gen_generated_content AS t2
            ON
                t1.generated_content_id = t2.id
            JOIN
                alphacoachbot.content_gen_content_generator_configs AS t3
            ON
                t2.content_generator_config_id = t3.id
            JOIN
                alphacoachbot.content_gen_content_types AS t4
            ON
                t3.content_type_id = t4.id
            JOIN
                alphacoachbot.standards AS t5
            ON
                t2.standard_id = t5.id
            WHERE
                t2.standard_id IN ({placeholders})
                AND t2.status = 'active'
                AND t1.attribute_name = 'difficulty'
                AND t1.attribute_value IN ('easy','medium', 'hard')
                AND t4.external_id = %s
            GROUP BY
                t2.standard_id,
                t5.external_id
            ORDER BY
                t2.standard_id
        """
        params = standard_ids + [question_type]
        cursor.execute(query, params)
        rows = cursor.fetchall()
        return rows
    except Exception as e:
        print(f"Error in fetch_difficulty_table_summary: {str(e)}")
        return []
    finally:
        cursor.close()
        connection.close()

def fetch_standard_details_by_external_id(external_id):
    """Fetch detailed standard information by external_id."""
    connection = connect_to_db()
    cursor = connection.cursor(dictionary=True)

    try:
        query = """
            SELECT
                s.id AS standard_id,
                s.external_id AS standard_external_id,
                s.description AS standard_description,
                eat.type AS attribute_type,
                ea.id,
                ea.external_id AS attribute_external_id,
                ea.value AS attribute_value,
                ea.properties AS attribute_properties,
                COALESCE(
                    JSON_ARRAYAGG(
                        JSON_OBJECT(
                            'type', eat2.type,
                            'id', ea2.id,
                            'external_id', ea2.external_id,
                            'value', ea2.value,
                            'properties', ea2.properties
                        )
                    ),
                    JSON_ARRAY()
                ) AS attached_attributes
            FROM standards AS s
            JOIN content_gen_standard_attribute_mappings AS sam
                ON sam.standard_id = s.id
            JOIN content_gen_extended_attributes AS ea
                ON ea.id = sam.attribute_id
                AND ea.use_in_content_generation = 1
            JOIN content_gen_extended_attribute_types AS eat
                ON eat.id = ea.type_id
            LEFT JOIN content_gen_extended_attribute_mappings AS cam
                ON cam.from_attribute_id = ea.id
            LEFT JOIN content_gen_extended_attributes AS ea2
                ON ea2.id = cam.to_attribute_id
                AND ea2.use_in_content_generation = 1
            LEFT JOIN content_gen_extended_attribute_types AS eat2
                ON eat2.id = ea2.type_id
            WHERE
                s.external_id = %s
                AND s.is_active = 1
            GROUP BY
                s.external_id,
                eat.type,
                ea.external_id,
                ea.value,
                ea.properties
        """
        cursor.execute(query, (external_id,))
        rows = cursor.fetchall()
        return rows
    except Exception as e:
        print(f"Error in fetch_standard_details_by_external_id: {str(e)}")
        return []
    finally:
        cursor.close()
        connection.close()

def update_nsb_hard_override(set_override: bool):
    """Update NSB configuration to set or remove hard override."""
    connection = connect_to_db()
    cursor = connection.cursor()
    
    try:
        if set_override:
            # Set Hard Override for NSB
            query = """
            UPDATE alphacoachbot.content_gen_content_generator_configs
            SET
                additional_configuration = '{
              "version": 2,
              "additive": true,
              "settings": {"enable_validator_as_reviewer": false},
              "generator": "Multiselect - Math - Grade 3-8 - NSB",
              "lambdaName": "coach-bot-production-external-content-generator",
              "validators": ["Math_Multiselect_Correctness_Validator", "Math_Multiselect_Correctness_Validator", "Math_MultiSelect_Alignment_Validator", "Math_Multiselect_Distractor_Plausibility_Validator", "Math_Multiselect_Explanation_Quality_Validator", "Math_Language_Style_Linter", "Math_Language_Style_Linter", "Math_ECL_Validator"],
              "transformers": ["simple_shuffling", "MCQMathLaTexFormatter", "dollar_sign_to_latex"],
              "additionalContent": [{"contentType": "difficulty_mapper", "configuration": {"mapper": {"tools": ["file_search"], "toolChoice": "auto", "userPrompt": ["''Grade: {{ grade}}''", "''Substandard: {{ standardDescription }}''", "''Multi Select Question: {{ generatedQuestion }}''", "''Hard characteristics: {{ difficultyDefinitionListHard }}''", "''Medium characteristics: {{ difficultyDefinitionListMedium }}''", "''Easy characteristics: {{ difficultyDefinitionListEasy }}''"], "assistantId": "asst_zjeew3ftH5ZQJtNvtujt2Uew"}, "scores_paths": ["score"]}}, {"contentType": "fields_generator", "configuration": {"fields": {"worked_example": "worked_example"}, "generator": "MathWorkedExamples"}}, {"contentType": "question_type_example_question", "configuration": {"exampleQuestionType": "MULTI_SELECT"}}],
              "generatorRoutingKey": "question_generator",
              "placeholdersOverride": {"difficulty": "Hard"}
            }'
            WHERE
                content_type_id = '297fcd70-25c3-11f0-85fd-0eb28d3c3f3f'
                AND external_id = 'Multiselect - Math - Grade 3-8 - NSB'
            """
        else:
            # Remove Hard Override for NSB
            query = """
            UPDATE alphacoachbot.content_gen_content_generator_configs
            SET
                additional_configuration = '{
              "version": 2,
              "additive": true,
              "settings": {"enable_validator_as_reviewer": false},
              "generator": "Multiselect - Math - Grade 3-8 - NSB",
              "lambdaName": "coach-bot-production-external-content-generator",
              "validators": ["Math_Multiselect_Correctness_Validator", "Math_Multiselect_Correctness_Validator", "Math_MultiSelect_Alignment_Validator", "Math_Multiselect_Distractor_Plausibility_Validator", "Math_Multiselect_Explanation_Quality_Validator", "Math_Language_Style_Linter", "Math_Language_Style_Linter", "Math_ECL_Validator"],
              "transformers": ["simple_shuffling", "MCQMathLaTexFormatter", "dollar_sign_to_latex"],
              "additionalContent": [{"contentType": "difficulty_mapper", "configuration": {"mapper": {"tools": ["file_search"], "toolChoice": "auto", "userPrompt": ["''Grade: {{ grade}}''", "''Substandard: {{ standardDescription }}''", "''Multi Select Question: {{ generatedQuestion }}''", "''Hard characteristics: {{ difficultyDefinitionListHard }}''", "''Medium characteristics: {{ difficultyDefinitionListMedium }}''", "''Easy characteristics: {{ difficultyDefinitionListEasy }}''"], "assistantId": "asst_zjeew3ftH5ZQJtNvtujt2Uew"}, "scores_paths": ["score"]}}, {"contentType": "fields_generator", "configuration": {"fields": {"worked_example": "worked_example"}, "generator": "MathWorkedExamples"}}, {"contentType": "question_type_example_question", "configuration": {"exampleQuestionType": "MULTI_SELECT"}}],
              "generatorRoutingKey": "question_generator"
            }'
            WHERE
                content_type_id = '297fcd70-25c3-11f0-85fd-0eb28d3c3f3f'
                AND external_id = 'Multiselect - Math - Grade 3-8 - NSB'
            """
        
        cursor.execute(query)
        connection.commit()
        return cursor.rowcount
    except Exception as e:
        print(f"Error in update_nsb_hard_override: {str(e)}")
        return 0
    finally:
        cursor.close()
        connection.close()

def update_sb_hard_override(set_override: bool):
    """Update SB configuration to set or remove hard override."""
    connection = connect_to_db()
    cursor = connection.cursor()
    
    try:
        if set_override:
            # Set Hard Override for SB
            query = """
            UPDATE alphacoachbot.content_gen_content_generator_configs
            SET
                additional_configuration = '{
              "version": 2,
              "additive": true,
              "generator": "Multiselect - Math - Grade 3-8 - SB",
              "lambdaName": "coach-bot-production-external-content-generator",
              "validators": ["Math_Multiselect_Correctness_Validator", "Math_Multiselect_Correctness_Validator", "Math_MultiSelect_Alignment_Validator", "Math_Multiselect_Distractor_Plausibility_Validator", "Math_Multiselect_Explanation_Quality_Validator", "Math_Language_Style_Linter", "Math_Language_Style_Linter", "Math_ECL_Validator"],
              "transformers": ["simple_shuffling", "MCQMathLaTexFormatter", "dollar_sign_to_latex"],
              "additionalContent": [{"contentType": "difficulty_mapper", "configuration": {"mapper": {"tools": ["file_search"], "toolChoice": "auto", "userPrompt": ["''Grade: {{ grade}}''", "''Substandard: {{ standardDescription }}''", "''Multi Select Question: {{ generatedQuestion }}''", "''Hard characteristics: {{ difficultyDefinitionListHard }}''", "''Medium characteristics: {{ difficultyDefinitionListMedium }}''", "''Easy characteristics: {{ difficultyDefinitionListEasy }}''"], "assistantId": "asst_zjeew3ftH5ZQJtNvtujt2Uew"}, "scores_paths": ["score"]}}, {"contentType": "fields_generator", "configuration": {"fields": {"worked_example": "worked_example"}, "generator": "MathWorkedExamples"}}],
              "generatorRoutingKey": "question_generator",
              "placeholdersOverride": {"difficulty": "Hard"}
            }'
            WHERE
                content_type_id = '29a317d7-25c3-11f0-85fd-0eb28d3c3f3f'
                AND external_id = 'Multiselect - Math - Grade 3-8 - SB'
            """
        else:
            # Remove Hard Override for SB
            query = """
            UPDATE alphacoachbot.content_gen_content_generator_configs
            SET
                additional_configuration = '{
              "version": 2,
              "additive": true,
              "generator": "Multiselect - Math - Grade 3-8 - SB",
              "lambdaName": "coach-bot-production-external-content-generator",
              "validators": ["Math_Multiselect_Correctness_Validator", "Math_Multiselect_Correctness_Validator", "Math_MultiSelect_Alignment_Validator", "Math_Multiselect_Distractor_Plausibility_Validator", "Math_Multiselect_Explanation_Quality_Validator", "Math_Language_Style_Linter", "Math_Language_Style_Linter", "Math_ECL_Validator"],
              "transformers": ["simple_shuffling", "MCQMathLaTexFormatter", "dollar_sign_to_latex"],
              "additionalContent": [{"contentType": "difficulty_mapper", "configuration": {"mapper": {"tools": ["file_search"], "toolChoice": "auto", "userPrompt": ["''Grade: {{ grade}}''", "''Substandard: {{ standardDescription }}''", "''Multi Select Question: {{ generatedQuestion }}''", "''Hard characteristics: {{ difficultyDefinitionListHard }}''", "''Medium characteristics: {{ difficultyDefinitionListMedium }}''", "''Easy characteristics: {{ difficultyDefinitionListEasy }}''"], "assistantId": "asst_zjeew3ftH5ZQJtNvtujt2Uew"}, "scores_paths": ["score"]}}, {"contentType": "fields_generator", "configuration": {"fields": {"worked_example": "worked_example"}, "generator": "MathWorkedExamples"}}],
              "generatorRoutingKey": "question_generator"
            }'
            WHERE
                content_type_id = '29a317d7-25c3-11f0-85fd-0eb28d3c3f3f'
                AND external_id = 'Multiselect - Math - Grade 3-8 - SB'
            """
        
        cursor.execute(query)
        connection.commit()
        return cursor.rowcount
    except Exception as e:
        print(f"Error in update_sb_hard_override: {str(e)}")
        return 0
    finally:
        cursor.close()
        connection.close()

def fetch_multiple_standard_details(external_ids: List[str]):
    """Fetch detailed standard information for multiple external_ids."""
    if not external_ids:
        return []
        
    connection = connect_to_db()
    cursor = connection.cursor(dictionary=True)

    try:
        # Create placeholders for the IN clause
        placeholders = ', '.join(['%s'] * len(external_ids))
        query = f"""
        SELECT
          s.id                                      AS standard_id,
          s.external_id                              AS standard_external_id,
          s.description                                 AS standard_description,
          eat.type                                   AS attribute_type,
          ea.id,
          ea.external_id                             AS attribute_external_id,
          ea.value                                   AS attribute_value,
          ea.properties                              AS attribute_properties,
          -- aggregate attached attrs into a JSON array (or [] if none):
          COALESCE(
            JSON_ARRAYAGG(
              JSON_OBJECT(
                'type', eat2.type,
                'id', ea2.id,
                'external_id', ea2.external_id,
                'value',       ea2.value,
                'properties',  ea2.properties
              )
            ),
            JSON_ARRAY()
          )                                          AS attached_attributes
        FROM standards AS s
          JOIN content_gen_standard_attribute_mappings AS sam
            ON sam.standard_id = s.id
          JOIN content_gen_extended_attributes AS ea
            ON ea.id = sam.attribute_id
           AND ea.use_in_content_generation = 1
          JOIN content_gen_extended_attribute_types AS eat
            ON eat.id = ea.type_id

          LEFT JOIN content_gen_extended_attribute_mappings AS cam
            ON cam.from_attribute_id = ea.id
          LEFT JOIN content_gen_extended_attributes AS ea2
            ON ea2.id = cam.to_attribute_id
           AND ea2.use_in_content_generation = 1
          LEFT JOIN content_gen_extended_attribute_types AS eat2
            ON eat2.id = ea2.type_id

        WHERE
          s.external_id IN ({placeholders})
          AND s.is_active = 1

        GROUP BY
          s.external_id,        
          eat.type,
          ea.external_id,
          ea.value,
          ea.properties
        """
        
        cursor.execute(query, external_ids)
        rows = cursor.fetchall()
        return rows
    except Exception as e:
        print(f"Error in fetch_multiple_standard_details: {str(e)}")
        return []
    finally:
        cursor.close()
        connection.close()

def fetch_question_status_by_ids(question_ids: List[str]):
    """Fetch question status information for a list of question IDs, including standard name."""
    if not question_ids:
        return []
        
    connection = connect_to_db()
    cursor = connection.cursor(dictionary=True)

    try:
        # Create placeholders for the IN clause
        placeholders = ', '.join(['%s'] * len(question_ids))
        query = f"""
        SELECT 
            c.id as "Question id",
            c.standard_id,
            s.external_id as "Standard Name",
            c.last_modified_on,
            c.status
        FROM alphacoachbot.content_gen_generated_content c
        LEFT JOIN alphacoachbot.standards s ON c.standard_id = s.id
        WHERE c.id IN ({placeholders})
        """
        
        cursor.execute(query, question_ids)
        rows = cursor.fetchall()
        return rows
    except Exception as e:
        print(f"Error in fetch_question_status_by_ids: {str(e)}")
        return []
    finally:
        cursor.close()
        connection.close()

def update_mcq_nsb_easy_override():
    """Update MCQ NSB configuration to set Easy override."""
    connection = connect_to_db()
    cursor = connection.cursor()
    
    try:
        query = """
            UPDATE alphacoachbot.content_gen_content_generator_configs
            SET
                additional_configuration = '{

"version": 2, 
"additive": true,
"settings": {"enable_validator_as_reviewer": true}, 
"generator": "MCQ - Math - Grade 1-8 - NSB", 
"lambdaName": "coach-bot-production-external-content-generator", 
"validators": ["MCQ_Correctness_Validator", "MCQ_Correctness_Validator", "MCQ_Alignment_Validator", "MCQ_Distractor_Plausibility_Validator", "MCQExplanationQualityValidator", "MCQExplanationQualityValidator", "Math_Language_Style_Linter", "Math_Language_Style_Linter", "MCQ_Simple_Correctness_Validator", {"type": "custom", "module": "similarity_validator", "params": {"prompt_name": "DuplicatesValidator-Test Copy"}}],
"transformers": ["simple_shuffling", "MCQMathLaTexFormatter", "dollar_sign_to_latex", "spliting_latex"], 
"additionalContent": [{"contentType": "difficulty_mapper", 
"configuration": {"mapper": "Math_difficulty_grader-team 2", 
"scores_paths": ["score"]}}, {"contentType": "fields_generator", "configuration": {"fields": {"worked_example": "worked_example"}, "generator": "MathWorkedExamples"}}],
"generatorRoutingKey": "question_generator",
"placeholdersOverride": {"difficulty": "Easy"}

}'
            WHERE
                content_type_id = 'e67c540d-190e-11f0-b555-0eb28d3c3f3f'
                AND external_id = 'MCQ - Math - Grade 3-8 - NSB - Worked Example - Team 2'
		AND id ='a0248fab-4c65-11f0-9ad2-0eb28d3c3f3f'
        """
        
        cursor.execute(query)
        connection.commit()
        return cursor.rowcount
    except Exception as e:
        print(f"Error in update_mcq_nsb_easy_override: {str(e)}")
        return 0
    finally:
        cursor.close()
        connection.close()

def update_mcq_nsb_medium_override():
    """Update MCQ NSB configuration to set Medium override."""
    connection = connect_to_db()
    cursor = connection.cursor()
    
    try:
        query = """
            UPDATE alphacoachbot.content_gen_content_generator_configs
            SET
                additional_configuration = '{

"version": 2, 
"additive": true,
"settings": {"enable_validator_as_reviewer": true}, 
"generator": "MCQ - Math - Grade 1-8 - NSB", 
"lambdaName": "coach-bot-production-external-content-generator", 
"validators": ["MCQ_Correctness_Validator", "MCQ_Correctness_Validator", "MCQ_Alignment_Validator", "MCQ_Distractor_Plausibility_Validator", "MCQExplanationQualityValidator", "MCQExplanationQualityValidator", "Math_Language_Style_Linter", "Math_Language_Style_Linter", "MCQ_Simple_Correctness_Validator", {"type": "custom", "module": "similarity_validator", "params": {"prompt_name": "DuplicatesValidator-Test Copy"}}],
"transformers": ["simple_shuffling", "MCQMathLaTexFormatter", "dollar_sign_to_latex", "spliting_latex"], 
"additionalContent": [{"contentType": "difficulty_mapper", 
"configuration": {"mapper": "Math_difficulty_grader-team 2", 
"scores_paths": ["score"]}}, {"contentType": "fields_generator", "configuration": {"fields": {"worked_example": "worked_example"}, "generator": "MathWorkedExamples"}}],
"generatorRoutingKey": "question_generator",
"placeholdersOverride": {"difficulty": "Medium"}

}'
            WHERE
                content_type_id = 'e67c540d-190e-11f0-b555-0eb28d3c3f3f'
                AND external_id = 'MCQ - Math - Grade 3-8 - NSB - Worked Example - Team 2'
		AND id ='a0248fab-4c65-11f0-9ad2-0eb28d3c3f3f'
        """
        
        cursor.execute(query)
        connection.commit()
        return cursor.rowcount
    except Exception as e:
        print(f"Error in update_mcq_nsb_medium_override: {str(e)}")
        return 0
    finally:
        cursor.close()
        connection.close()

def update_mcq_nsb_hard_override():
    """Update MCQ NSB configuration to set Hard override."""
    connection = connect_to_db()
    cursor = connection.cursor()
    
    try:
        query = """
            UPDATE alphacoachbot.content_gen_content_generator_configs
            SET
                additional_configuration = '{

"version": 2, 
"additive": true,
"settings": {"enable_validator_as_reviewer": true}, 
"generator": "MCQ - Math - Grade 1-8 - NSB", 
"lambdaName": "coach-bot-production-external-content-generator", 
"validators": ["MCQ_Correctness_Validator", "MCQ_Correctness_Validator", "MCQ_Alignment_Validator", "MCQ_Distractor_Plausibility_Validator", "MCQExplanationQualityValidator", "MCQExplanationQualityValidator", "Math_Language_Style_Linter", "Math_Language_Style_Linter", "MCQ_Simple_Correctness_Validator", {"type": "custom", "module": "similarity_validator", "params": {"prompt_name": "DuplicatesValidator-Test Copy"}}],
"transformers": ["simple_shuffling", "MCQMathLaTexFormatter", "dollar_sign_to_latex", "spliting_latex"], 
"additionalContent": [{"contentType": "difficulty_mapper", 
"configuration": {"mapper": "Math_difficulty_grader-team 2", 
"scores_paths": ["score"]}}, {"contentType": "fields_generator", "configuration": {"fields": {"worked_example": "worked_example"}, "generator": "MathWorkedExamples"}}],
"generatorRoutingKey": "question_generator",
"placeholdersOverride": {"difficulty": "Hard"}

}'
            WHERE
                content_type_id = 'e67c540d-190e-11f0-b555-0eb28d3c3f3f'
                AND external_id = 'MCQ - Math - Grade 3-8 - NSB - Worked Example - Team 2'
		AND id ='a0248fab-4c65-11f0-9ad2-0eb28d3c3f3f'
        
        """
        
        cursor.execute(query)
        connection.commit()
        return cursor.rowcount
    except Exception as e:
        print(f"Error in update_mcq_nsb_hard_override: {str(e)}")
        return 0
    finally:
        cursor.close()
        connection.close()

def update_mcq_nsb_remove_override():
    """Update MCQ NSB configuration to remove override."""
    connection = connect_to_db()
    cursor = connection.cursor()
    
    try:
        query = """
            UPDATE alphacoachbot.content_gen_content_generator_configs
            SET
                additional_configuration = '{

"version": 2, 
"additive": true,
"settings": {"enable_validator_as_reviewer": true}, 
"generator": "MCQ - Math - Grade 1-8 - NSB", 
"lambdaName": "coach-bot-production-external-content-generator", 
"validators": ["MCQ_Correctness_Validator", "MCQ_Correctness_Validator", "MCQ_Alignment_Validator", "MCQ_Distractor_Plausibility_Validator", "MCQExplanationQualityValidator", "MCQExplanationQualityValidator", "Math_Language_Style_Linter", "Math_Language_Style_Linter", "MCQ_Simple_Correctness_Validator", {"type": "custom", "module": "similarity_validator", "params": {"prompt_name": "DuplicatesValidator-Test Copy"}}],
"transformers": ["simple_shuffling", "MCQMathLaTexFormatter", "dollar_sign_to_latex", "spliting_latex"], 
"additionalContent": [{"contentType": "difficulty_mapper", 
"configuration": {"mapper": "Math_difficulty_grader-team 2", 
"scores_paths": ["score"]}}, {"contentType": "fields_generator", "configuration": {"fields": {"worked_example": "worked_example"}, "generator": "MathWorkedExamples"}}],
"generatorRoutingKey": "question_generator"

}'
            WHERE
                content_type_id = 'e67c540d-190e-11f0-b555-0eb28d3c3f3f'
                AND external_id = 'MCQ - Math - Grade 3-8 - NSB - Worked Example - Team 2'
		AND id ='a0248fab-4c65-11f0-9ad2-0eb28d3c3f3f'
        """
        
        cursor.execute(query)
        connection.commit()
        return cursor.rowcount
    except Exception as e:
        print(f"Error in update_mcq_nsb_remove_override: {str(e)}")
        return 0
    finally:
        cursor.close()
        connection.close()

def update_mcq_sb_easy_override():
    """Update MCQ SB configuration to set Easy override."""
    connection = connect_to_db()
    cursor = connection.cursor()
    
    try:
        query = """
            UPDATE alphacoachbot.content_gen_content_generator_configs
            SET
                additional_configuration = '{

"version": 2,
"additive": true,
"generator": "MCQ - Math - Grade 3-8 - SB",
"lambdaName": "coach-bot-production-external-content-generator",
"validators": ["MCQ_Correctness_Validator", "MCQ_Alignment_Validator", "MCQ_Distractor_Plausibility_Validator", "MCQExplanationQualityValidator", "Math_Language_Style_Linter", "MCQ_Correctness_Validator"], "transformers": ["simple_shuffling", "MCQMathLaTexFormatter", "dollar_sign_to_latex"],
"additionalContent": [{"contentType": "difficulty_mapper",
"configuration": {"mapper": "Math_difficulty_grader", "scores_paths": ["score"]}}, {"contentType": "fields_generator", "configuration": {"fields": {"worked_example": "worked_example"},
"generator": "MathWorkedExamples", "attachStimulus": true}}],
"generatorRoutingKey": "question_generator",
"placeholdersOverride": {"difficulty": "Easy"}


}

'
            WHERE
                content_type_id = '61c33843-190f-11f0-b555-0eb28d3c3f3f'
                AND external_id = 'MCQ - Math - Grade 3-8 - SB - Worked Example - Team 2'
		AND id ='2032c239-5694-11f0-9ad2-0eb28d3c3f3f'
        """
        
        cursor.execute(query)
        connection.commit()
        return cursor.rowcount
    except Exception as e:
        print(f"Error in update_mcq_sb_easy_override: {str(e)}")
        return 0
    finally:
        cursor.close()
        connection.close()

def update_mcq_sb_medium_override():
    """Update MCQ SB configuration to set Medium override."""
    connection = connect_to_db()
    cursor = connection.cursor()
    
    try:
        query = """
            UPDATE alphacoachbot.content_gen_content_generator_configs
            SET
                additional_configuration = '{

"version": 2,
"additive": true,
"generator": "MCQ - Math - Grade 3-8 - SB",
"lambdaName": "coach-bot-production-external-content-generator",
"validators": ["MCQ_Correctness_Validator", "MCQ_Alignment_Validator", "MCQ_Distractor_Plausibility_Validator", "MCQExplanationQualityValidator", "Math_Language_Style_Linter", "MCQ_Correctness_Validator"], "transformers": ["simple_shuffling", "MCQMathLaTexFormatter", "dollar_sign_to_latex"],
"additionalContent": [{"contentType": "difficulty_mapper",
"configuration": {"mapper": "Math_difficulty_grader", "scores_paths": ["score"]}}, {"contentType": "fields_generator", "configuration": {"fields": {"worked_example": "worked_example"},
"generator": "MathWorkedExamples", "attachStimulus": true}}],
"generatorRoutingKey": "question_generator",
"placeholdersOverride": {"difficulty": "Medium"}


}

'
            WHERE
                content_type_id = '61c33843-190f-11f0-b555-0eb28d3c3f3f'
                AND external_id = 'MCQ - Math - Grade 3-8 - SB - Worked Example - Team 2'
		AND id ='2032c239-5694-11f0-9ad2-0eb28d3c3f3f'
        """
        
        cursor.execute(query)
        connection.commit()
        return cursor.rowcount
    except Exception as e:
        print(f"Error in update_mcq_sb_medium_override: {str(e)}")
        return 0
    finally:
        cursor.close()
        connection.close()

def update_mcq_sb_hard_override():
    """Update MCQ SB configuration to set Hard override."""
    connection = connect_to_db()
    cursor = connection.cursor()
    
    try:
        query = """
            UPDATE alphacoachbot.content_gen_content_generator_configs
            SET
                additional_configuration = '{

"version": 2,
"additive": true,
"generator": "MCQ - Math - Grade 3-8 - SB",
"lambdaName": "coach-bot-production-external-content-generator",
"validators": ["MCQ_Correctness_Validator", "MCQ_Alignment_Validator", "MCQ_Distractor_Plausibility_Validator", "MCQExplanationQualityValidator", "Math_Language_Style_Linter", "MCQ_Correctness_Validator"], "transformers": ["simple_shuffling", "MCQMathLaTexFormatter", "dollar_sign_to_latex"],
"additionalContent": [{"contentType": "difficulty_mapper",
"configuration": {"mapper": "Math_difficulty_grader", "scores_paths": ["score"]}}, {"contentType": "fields_generator", "configuration": {"fields": {"worked_example": "worked_example"},
"generator": "MathWorkedExamples", "attachStimulus": true}}],
"generatorRoutingKey": "question_generator",
"placeholdersOverride": {"difficulty": "Hard"}


}

'
            WHERE
                content_type_id = '61c33843-190f-11f0-b555-0eb28d3c3f3f'
                AND external_id = 'MCQ - Math - Grade 3-8 - SB - Worked Example - Team 2'
		AND id ='2032c239-5694-11f0-9ad2-0eb28d3c3f3f'
        """
        
        cursor.execute(query)
        connection.commit()
        return cursor.rowcount
    except Exception as e:
        print(f"Error in update_mcq_sb_hard_override: {str(e)}")
        return 0
    finally:
        cursor.close()
        connection.close()

def update_mcq_sb_remove_override():
    """Update MCQ SB configuration to remove override."""
    connection = connect_to_db()
    cursor = connection.cursor()
    
    try:
        query = """
            UPDATE alphacoachbot.content_gen_content_generator_configs
            SET
                additional_configuration = '{

"version": 2,
"additive": true,
"generator": "MCQ - Math - Grade 3-8 - SB",
"lambdaName": "coach-bot-production-external-content-generator",
"validators": ["MCQ_Correctness_Validator", "MCQ_Alignment_Validator", "MCQ_Distractor_Plausibility_Validator", "MCQExplanationQualityValidator", "Math_Language_Style_Linter", "MCQ_Correctness_Validator"], "transformers": ["simple_shuffling", "MCQMathLaTexFormatter", "dollar_sign_to_latex"],
"additionalContent": [{"contentType": "difficulty_mapper",
"configuration": {"mapper": "Math_difficulty_grader", "scores_paths": ["score"]}}, {"contentType": "fields_generator", "configuration": {"fields": {"worked_example": "worked_example"},
"generator": "MathWorkedExamples", "attachStimulus": true}}],
"generatorRoutingKey": "question_generator"


}

'
            WHERE
                content_type_id = '61c33843-190f-11f0-b555-0eb28d3c3f3f'
                AND external_id = 'MCQ - Math - Grade 3-8 - SB - Worked Example - Team 2'
		AND id ='2032c239-5694-11f0-9ad2-0eb28d3c3f3f'
        """
        
        cursor.execute(query)
        connection.commit()
        return cursor.rowcount
    except Exception as e:
        print(f"Error in update_mcq_sb_remove_override: {str(e)}")
        return 0
    finally:
        cursor.close()
        connection.close()

def fetch_questions_by_standard_name_and_type(standard_external_id, question_type):
    """Fetch questions by standard external ID and question type for FindUnique functionality."""
    connection = connect_to_db()
    cursor = connection.cursor(dictionary=True)

    try:
        query = """
            SELECT
                t2.id AS generated_content_id,
                t2.content
            FROM
                alphacoachbot.content_gen_generated_content AS t2
            JOIN
                alphacoachbot.content_gen_content_generator_configs AS t3
            ON
                t2.content_generator_config_id = t3.id
            JOIN
                alphacoachbot.content_gen_content_types AS t4
            ON
                t3.content_type_id = t4.id
            WHERE
                t2.standard_id IN (
                    SELECT id FROM standards WHERE external_id = %s
                    AND is_active=1
                )
                AND t2.status = 'active'
                AND t4.external_id = %s
        """
        cursor.execute(query, (standard_external_id, question_type))
        rows = cursor.fetchall()
        return rows
    except Exception as e:
        print(f"Error in fetch_questions_by_standard_name_and_type: {str(e)}")
        return []
    finally:
        cursor.close()
        connection.close()

def update_nsb_medium_override():
    """Update NSB configuration to set Medium override."""
    connection = connect_to_db()
    cursor = connection.cursor()
    try:
        query = """
        UPDATE alphacoachbot.content_gen_content_generator_configs
        SET
            additional_configuration = '{
          "version": 2,
          "additive": true,
          "settings": {"enable_validator_as_reviewer": false},
          "generator": "Multiselect - Math - Grade 3-8 - NSB",
          "lambdaName": "coach-bot-production-external-content-generator",
          "validators": ["Math_Multiselect_Correctness_Validator", "Math_Multiselect_Correctness_Validator", "Math_MultiSelect_Alignment_Validator", "Math_Multiselect_Distractor_Plausibility_Validator", "Math_Multiselect_Explanation_Quality_Validator", "Math_Language_Style_Linter", "Math_Language_Style_Linter", "Math_ECL_Validator"],
          "transformers": ["simple_shuffling", "MCQMathLaTexFormatter", "dollar_sign_to_latex"],
          "additionalContent": [{"contentType": "difficulty_mapper", "configuration": {"mapper": {"tools": ["file_search"], "toolChoice": "auto", "userPrompt": ["''Grade: {{ grade}}''", "''Substandard: {{ standardDescription }}''", "''Multi Select Question: {{ generatedQuestion }}''", "''Hard characteristics: {{ difficultyDefinitionListHard }}''", "''Medium characteristics: {{ difficultyDefinitionListMedium }}''", "''Easy characteristics: {{ difficultyDefinitionListEasy }}''"], "assistantId": "asst_zjeew3ftH5ZQJtNvtujt2Uew"}, "scores_paths": ["score"]}}, {"contentType": "fields_generator", "configuration": {"fields": {"worked_example": "worked_example"}, "generator": "MathWorkedExamples"}}, {"contentType": "question_type_example_question", "configuration": {"exampleQuestionType": "MULTI_SELECT"}}],
          "generatorRoutingKey": "question_generator",
          "placeholdersOverride": {"difficulty": "Medium"}
        }'
        WHERE
            content_type_id = '297fcd70-25c3-11f0-85fd-0eb28d3c3f3f'
            AND external_id = 'Multiselect - Math - Grade 3-8 - NSB'
        """
        cursor.execute(query)
        connection.commit()
        return cursor.rowcount
    except Exception as e:
        print(f"Error in update_nsb_medium_override: {str(e)}")
        return 0
    finally:
        cursor.close()
        connection.close()

def update_sb_medium_override():
    """Update SB configuration to set Medium override."""
    connection = connect_to_db()
    cursor = connection.cursor()
    try:
        query = """
        UPDATE alphacoachbot.content_gen_content_generator_configs
        SET
            additional_configuration = '{
          "version": 2,
          "additive": true,
          "generator": "Multiselect - Math - Grade 3-8 - SB",
          "lambdaName": "coach-bot-production-external-content-generator",
          "validators": ["Math_Multiselect_Correctness_Validator", "Math_Multiselect_Correctness_Validator", "Math_MultiSelect_Alignment_Validator", "Math_Multiselect_Distractor_Plausibility_Validator", "Math_Multiselect_Explanation_Quality_Validator", "Math_Language_Style_Linter", "Math_Language_Style_Linter", "Math_ECL_Validator"],
          "transformers": ["simple_shuffling", "MCQMathLaTexFormatter", "dollar_sign_to_latex"],
          "additionalContent": [{"contentType": "difficulty_mapper", "configuration": {"mapper": {"tools": ["file_search"], "toolChoice": "auto", "userPrompt": ["''Grade: {{ grade}}''", "''Substandard: {{ standardDescription }}''", "''Multi Select Question: {{ generatedQuestion }}''", "''Hard characteristics: {{ difficultyDefinitionListHard }}''", "''Medium characteristics: {{ difficultyDefinitionListMedium }}''", "''Easy characteristics: {{ difficultyDefinitionListEasy }}''"], "assistantId": "asst_zjeew3ftH5ZQJtNvtujt2Uew"}, "scores_paths": ["score"]}}, {"contentType": "fields_generator", "configuration": {"fields": {"worked_example": "worked_example"}, "generator": "MathWorkedExamples"}}],
          "generatorRoutingKey": "question_generator",
          "placeholdersOverride": {"difficulty": "Medium"}
        }'
        WHERE
            content_type_id = '29a317d7-25c3-11f0-85fd-0eb28d3c3f3f'
            AND external_id = 'Multiselect - Math - Grade 3-8 - SB'
        """
        cursor.execute(query)
        connection.commit()
        return cursor.rowcount
    except Exception as e:
        print(f"Error in update_sb_medium_override: {str(e)}")
        return 0
    finally:
        cursor.close()
        connection.close()

def fetch_question_content_by_id(question_id):
    """Fetch question content by ID."""
    if not question_id:
        return None
        
    connection = connect_to_db()
    cursor = connection.cursor(dictionary=True)

    try:
        query = """
            SELECT content
            FROM alphacoachbot.content_gen_generated_content
            WHERE id = %s
        """
        cursor.execute(query, (question_id,))
        result = cursor.fetchone()
        return result['content'] if result else None
    except Exception as e:
        print(f"Error in fetch_question_content_by_id: {str(e)}")
        return None
    finally:
        cursor.close()
        connection.close()

def update_question_content_by_id(question_id, new_content):
    """Update question content by ID."""
    if not question_id or not new_content:
        return 0
        
    connection = connect_to_db()
    cursor = connection.cursor()

    try:
        query = """
            UPDATE alphacoachbot.content_gen_generated_content
            SET content = %s
            WHERE id = %s
        """
        cursor.execute(query, (new_content, question_id))
        connection.commit()
        return cursor.rowcount
    except Exception as e:
        print(f"Error in update_question_content_by_id: {str(e)}")
        return 0
    finally:
        cursor.close()
        connection.close()

def fetch_standard_attributes_by_type(standard_external_id, type_id):
    """Fetch standard attributes by external_id and type_id."""
    if not standard_external_id or not type_id:
        return []
        
    connection = connect_to_db()
    cursor = connection.cursor(dictionary=True)

    try:
        query = """
            SELECT 
                ea.id,
                ea.external_id,
                ea.value,
                ea.properties,
                eat.type AS attribute_type
            FROM content_gen_extended_attributes ea
            JOIN content_gen_extended_attribute_types eat ON ea.type_id = eat.id
            WHERE ea.id IN (
                SELECT attribute_id FROM content_gen_standard_attribute_mappings
                WHERE standard_id IN (
                    SELECT id FROM standards WHERE external_id = %s
                    AND is_active=1
                )
            )
            AND ea.use_in_content_generation = 1
            AND ea.type_id = %s
        """
        cursor.execute(query, (standard_external_id, type_id))
        rows = cursor.fetchall()
        return rows
    except Exception as e:
        print(f"Error in fetch_standard_attributes_by_type: {str(e)}")
        return []
    finally:
        cursor.close()
        connection.close()

def update_standard_attribute_value(attribute_external_id, new_value):
    """Update standard attribute value by external_id."""
    if not attribute_external_id or not new_value:
        return 0
        
    connection = connect_to_db()
    cursor = connection.cursor()

    try:
        query = """
            UPDATE alphacoachbot.content_gen_extended_attributes
            SET value = %s
            WHERE external_id = %s
        """
        cursor.execute(query, (new_value, attribute_external_id))
        connection.commit()
        return cursor.rowcount
    except Exception as e:
        print(f"Error in update_standard_attribute_value: {str(e)}")
        return 0
    finally:
        cursor.close()
        connection.close()

def update_standard_attribute_properties(attribute_external_id, new_properties):
    """Update standard attribute properties by external_id."""
    if not attribute_external_id or not new_properties:
        return 0
        
    connection = connect_to_db()
    cursor = connection.cursor()

    try:
        query = """
            UPDATE alphacoachbot.content_gen_extended_attributes
            SET properties = %s
            WHERE external_id = %s
        """
        cursor.execute(query, (new_properties, attribute_external_id))
        connection.commit()
        return cursor.rowcount
    except Exception as e:
        print(f"Error in update_standard_attribute_properties: {str(e)}")
        return 0
    finally:
        cursor.close()
        connection.close()

def fetch_questions_by_standard_and_config(standard_external_id, config_id):
    """Fetch questions by standard external_id and content_generator_config_id."""
    if not standard_external_id or not config_id:
        return []
        
    connection = connect_to_db()
    cursor = connection.cursor(dictionary=True)

    try:
        query = """
            SELECT id, content 
            FROM alphacoachbot.content_gen_generated_content 
            WHERE standard_id IN (
                SELECT id FROM standards WHERE external_id = %s
                AND is_active=1
            )
            AND content_generator_config_id = %s
            AND status = 'active'
        """
        cursor.execute(query, (standard_external_id, config_id))
        rows = cursor.fetchall()
        return rows
    except Exception as e:
        print(f"Error in fetch_questions_by_standard_and_config: {str(e)}")
        return []
    finally:
        cursor.close()
        connection.close()

def fetch_questions_by_ids_direct(question_ids):
    """Fetch questions by their IDs directly."""
    if not question_ids:
        return []
        
    connection = connect_to_db()
    cursor = connection.cursor(dictionary=True)

    try:
        # Format the IDs for the IN clause
        placeholders = ', '.join(['%s'] * len(question_ids))
        query = f"""
            SELECT id, content 
            FROM alphacoachbot.content_gen_generated_content 
            WHERE id IN ({placeholders})
            AND status = 'active'
        """
        cursor.execute(query, question_ids)
        rows = cursor.fetchall()
        return rows
    except Exception as e:
        print(f"Error in fetch_questions_by_ids_direct: {str(e)}")
        return []
    finally:
        cursor.close()
        connection.close()

def fetch_target_data(standard_external_id, content_type_id):
    """Fetch target data for a given standard and content type."""
    try:
        conn = connect_to_db()
        cursor = conn.cursor(dictionary=True)
        
        query = """
        SELECT * FROM content_gen_quantity_targets
        WHERE
            standard_id = (SELECT id FROM standards WHERE external_id = %s AND is_active=1)
            AND content_type_id = %s
            AND created_on >= '2025-04-01 00:00:01'
            
            
        """
        
        cursor.execute(query, (standard_external_id, content_type_id))
        result = cursor.fetchone()
        
        cursor.close()
        conn.close()
        
        return result
    except Exception as e:
        print(f"Error fetching target data: {str(e)}")
        return None

def update_target_data(standard_external_id, content_type_id, target_quantity=None, is_active=None, 
                      deactivation_reason=None, failed_attempts=None, max_failed_attempts=None):
    """Update target data for a given standard and content type."""
    try:
        conn = connect_to_db()
        cursor = conn.cursor()
        
        # Build dynamic query based on provided parameters
        update_parts = []
        params = []
        
        if target_quantity is not None:
            update_parts.append("tgt.target_quantity = %s")
            params.append(target_quantity)
        
        if is_active is not None:
            update_parts.append("tgt.is_active = %s")
            params.append(is_active)
        
        if deactivation_reason is not None:
            update_parts.append("tgt.deactivation_reason = %s")
            params.append(deactivation_reason)
        
        if failed_attempts is not None:
            update_parts.append("tgt.failed_attempts = %s")
            params.append(failed_attempts)
        
        if max_failed_attempts is not None:
            update_parts.append("tgt.max_failed_attempts = %s")
            params.append(max_failed_attempts)
        
        # Always update last_modified_on
        update_parts.append("tgt.last_modified_on = NOW()")
        
        if not update_parts:
            cursor.close()
            conn.close()
            return 0
        
        query = f"""
        UPDATE content_gen_quantity_targets AS tgt
        JOIN standards AS std ON std.id = tgt.standard_id
        SET {', '.join(update_parts)}
        WHERE
            std.external_id = %s
            AND tgt.content_type_id = %s
        """
        
        params.extend([standard_external_id, content_type_id])
        
        cursor.execute(query, params)
        rows_affected = cursor.rowcount
        
        conn.commit()
        cursor.close()
        conn.close()
        
        return rows_affected
    except Exception as e:
        print(f"Error updating target data: {str(e)}")
        return 0

def fetch_lo_based_data(standard_external_id):
    """Fetch LO Based data for a given standard external ID."""
    try:
        conn = connect_to_db()
        cursor = conn.cursor(dictionary=True)
        
        query = """
        SELECT gea_lo.id, gea_lo.value, COUNT(ggc.id) as content_count
        FROM standards AS s
        JOIN content_gen_standard_attribute_mappings AS gsam ON s.id=gsam.standard_id
        JOIN content_gen_extended_attributes AS gea_lo ON gea_lo.id=gsam.attribute_id AND gea_lo.type_id='00c04bb1-90a4-11ee-8829-0eb28d3c3f3f' AND gea_lo.use_in_content_generation=true
        LEFT OUTER JOIN content_gen_content_attribute_mappings AS gcam ON gea_lo.id=gcam.attribute_id
        LEFT OUTER JOIN content_gen_generated_content AS ggc ON ggc.id=gcam.generated_content_id
        LEFT OUTER JOIN content_gen_content_generator_configs AS gcgc ON gcgc.id=ggc.content_generator_config_id
        WHERE 
             s.external_id = %s
         AND (ggc.status='active' or ggc.id IS NULL)
         AND s.is_active=true
         GROUP BY gea_lo.value 
         ORDER BY ggc.created_on DESC
        """
        
        cursor.execute(query, (standard_external_id,))
        rows = cursor.fetchall()
        
        cursor.close()
        conn.close()
        
        return rows
    except Exception as e:
        print(f"Error fetching LO based data: {str(e)}")
        return []

def fetch_inactive_lo_data(standard_external_id):
    """Fetch inactive LO data for a given standard external ID."""
    try:
        conn = connect_to_db()
        cursor = conn.cursor(dictionary=True)
        
        query = """
        SELECT gea_lo.id, gea_lo.value, gea_lo.use_in_content_generation
        FROM content_gen_extended_attributes gea_lo
        WHERE gea_lo.id IN (
            SELECT attribute_id FROM content_gen_standard_attribute_mappings
            WHERE standard_id IN (
                SELECT id FROM standards WHERE external_id = %s
            )
        )
        AND gea_lo.use_in_content_generation = 0
        AND gea_lo.type_id = '00c04bb1-90a4-11ee-8829-0eb28d3c3f3f'
        ORDER BY gea_lo.value
        """
        
        cursor.execute(query, (standard_external_id,))
        rows = cursor.fetchall()
        
        cursor.close()
        conn.close()
        
        return rows
    except Exception as e:
        print(f"Error fetching inactive LO data: {str(e)}")
        return []

def update_lo_status(lo_id, use_in_content_generation):
    """Update LO status (active/inactive) by ID."""
    try:
        conn = connect_to_db()
        cursor = conn.cursor()
        
        query = """
        UPDATE content_gen_extended_attributes
        SET use_in_content_generation = %s
        WHERE id = %s
        """
        
        cursor.execute(query, (use_in_content_generation, lo_id))
        rows_affected = cursor.rowcount
        
        conn.commit()
        cursor.close()
        conn.close()
        
        return rows_affected
    except Exception as e:
        print(f"Error updating LO status: {str(e)}")
        return 0
