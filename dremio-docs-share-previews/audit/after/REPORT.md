# Audit report

59 pages: 58 SQL function pages and the docs home page.

| Check | Pages |
|---|---|
| share_image_broken | 0 |
| description_is_category_line | 0 |
| description_is_markdown_heading | 0 |
| distinct_function_descriptions | 58 |
| pages_without_one_h1 | 0 |
| pages_with_duplicate_examples | 4 |
| pages_with_broken_placeholders | 0 |

## Per page

| Page | Share image status | Description | Duplicate examples | Broken placeholders |
|---|---|---|---|---|
| ABS | 200 | Computes the absolute value of a numeric expression. | 0 |  |
| AI_COMPLETE | 200 | Sends a prompt to a large language model (LLM) service and returns the text response. | 0 |  |
| ARRAY_AGG | 200 | Returns an array of the aggregated values. | 0 |  |
| ARRAY_CONTAINS | 200 | Returns whether a list contains a given value. | 0 |  |
| ARRAY_MAX | 200 | Returns the maximum value of a list. | 1 |  |
| ARRAY_REMOVE_AT | 200 | Returns the input array with the element at the specified position removed. | 0 |  |
| ASCII | 200 | Returns the ASCII code for the first character of a string. | 0 |  |
| BASE64 | 200 | Encodes a binary value as a Base64 string. | 0 |  |
| BITWISE_OR | 200 | Returns the bitwise OR of two integer expressions. | 0 |  |
| BOOL_AND | 200 | Returns TRUE if all non-NULL input values are TRUE, otherwise FALSE. | 0 |  |
| CASE | 200 | Evaluates a list of conditions and returns the first matching result. | 0 |  |
| CHAR_LENGTH | 200 | Returns the character length of the input string. | 0 |  |
| CONCAT_WS | 200 | Concatenates two or more strings with a separator. | 0 |  |
| CONVERT_TO | 200 | Converts a value to binary using the specified encoding. | 0 |  |
| COUNT | 200 | Returns the total number of records for the specified expression. | 0 |  |
| CURRENT_DATE | 200 | Returns the current DATE of the system. | 0 |  |
| DATEDIFF | 200 | Returns the number of days between two DATE or TIMESTAMP values. | 0 |  |
| DATE_SUB | 200 | Subtracts days or an SQL INTERVAL from a DATE or TIMESTAMP value. | 0 |  |
| DAYOFYEAR | 200 | Returns the day of the year (from 1 to 366) of a DATE or TIMESTAMP value. | 0 |  |
| ENCODE | 200 | Encodes the input expression using the specified charSet character encoding. | 0 |  |
| FACTORIAL | 200 | Computes the factorial of an integer. | 0 |  |
| FROM_UTC_TIMESTAMP | 200 | Converts a UTC TIMESTAMP to the specified timezone. | 0 |  |
| GREATEST | 200 | Returns the largest value from a list of expressions. | 0 |  |
| ILIKE | 200 | Tests whether an expression matches a pattern. | 0 |  |
| ISDATE | 200 | Returns true if the string can be parsed as a date in ISO format (YYYY-MM-DD or YY-MM-DD, with an optional time), false otherwise. | 0 |  |
| IS_DECIMAL | 200 | Returns TRUE if the input expression is a VARIANT<DECIMAL>. | 0 |  |
| IS_MEMBER | 200 | Returns TRUE if the current user is a member of the specified role and FALSE otherwise. | 0 |  |
| IS_UTF8 | 200 | Returns whether an expression is valid UTF-8. | 0 |  |
| IS__NOT__DISTINCT_FROM | 200 | Compares two expressions to determine whether they have the same or different values. | 0 |  |
| LAST_DAY | 200 | Returns the last day of the month for the specified DATE or TIMESTAMP. | 0 |  |
| LEAST | 200 | Returns the smallest value from a list of expressions. | 0 |  |
| LISTAGG | 200 | Concatenates values into a single string with an optional separator (default empty string). | 0 |  |
| LOCATE | 200 | Returns the 1-based position of the first occurrence of a substring within a string. | 0 |  |
| LSHIFT | 200 | Shifts the bits of the input value to the left by the specified number of positions. | 2 |  |
| MASK_FIRST_N | 200 | Returns a masked version of a string with the first num_chars characters masked and the rest left visible. | 0 |  |
| MAX | 200 | Returns the maximum value among the non-NULL input values. | 0 |  |
| MINDIR | 200 | Returns the name of the subdirectory that ranks lowest in case-sensitive alphanumeric order. | 0 |  |
| NDV | 200 | Returns an approximate distinct value count, similar to COUNT(DISTINCT expr). | 0 |  |
| NULLIF | 200 | Returns NULL if expression1 equals expression2, otherwise returns expression1. | 0 |  |
| PARSE_URL | 200 | Returns the specified part of the URL or the value for the specified QUERY key. | 0 |  |
| PMOD | 200 | Returns the positive remainder of a division. | 0 |  |
| QUOTE | 200 | Returns a result that can be used as a properly escaped data value in a SQL statement. | 0 |  |
| REGEXP_EXTRACT | 200 | Extracts the first substring that matches a regular expression pattern and returns the specified capture group, or group 1 by default. | 0 |  |
| REPEAT | 200 | Repeats the input string the specified number of times. | 0 |  |
| ROUND | 200 | Returns the rounded value for the inputted value. | 0 |  |
| SECOND | 200 | Extracts the second number (from 0 to 59) for a given DATE, TIME, or TIMESTAMP value. | 0 |  |
| SHA__SHA1 | 200 | Returns the SHA-1 hash of the input as a 40-character hexadecimal string. | 0 |  |
| SIZE | 200 | Returns the number of entries in a map or elements in an array. | 0 |  |
| STDDEV | 200 | Returns the sample standard deviation of non-NULL input values. | 0 |  |
| ST_FROMGEOHASH | 200 | Decodes a Geohash string and returns a struct with Latitude and Longitude fields for the center of the Geohash. | 0 |  |
| SUBSTRING_INDEX | 200 | Returns everything before or after the Nth occurrence of a delimiter. | 0 |  |
| TIMESTAMPADD | 200 | Adds a specified number of interval units (or subtracts them, if the count is negative) to a DATE, TIMESTAMP, or TIME value. | 0 |  |
| TO_DATE | 200 | Converts the input expression to a DATE. | 2 |  |
| TO_TIMESTAMP | 200 | Converts the input expression to a TIMESTAMP. | 2 |  |
| TRIM | 200 | Removes leading, trailing, or both spaces or characters from a string. | 0 |  |
| TYPEOF | 200 | Returns the type name of the expression as a string. | 0 |  |
| UPPER | 200 | Returns the input expression with all the characters converted to uppercase. | 0 |  |
| VERSION | 200 | Returns the current version of Dremio. | 0 |  |
| home | 200 | Dremio Enterprise Documentation | 0 |  |
