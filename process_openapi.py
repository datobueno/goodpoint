import json

# Load the current OpenAPI spec
with open('/Users/lombi/Documents/highlights-clean/openapi_bundle.json', 'r') as f:
    spec = json.load(f)

# Enhance paths with better descriptions
if 'paths' in spec:
    for path, methods in spec['paths'].items():
        for method, details in methods.items():
            if 'summary' not in details:
                details['summary'] = details.get('operationId', 'Operation description')
            
            if 'description' not in details:
                # Add better descriptions based on the endpoint
                if '/semantic-search/search' in path:
                    details['description'] = '''Advanced semantic search endpoint that finds semantically similar content across documents.
                    
                    **Request Body Parameters:**
                    - `query` (string, required): The search query in natural language. This is the main search term or phrase you want to find semantically similar content for.
                    - `top_k` (integer, optional): Maximum number of results to return (1-50, default: 10). Controls how many results are returned in the response.
                    - `scope_keys` (array[string], optional): Specific collections/folders to search within. If not provided, searches across all available collections. Use collection keys from the /api/zotero/tree endpoint.
                    - `source_ids` (array[string], optional): Specific documents to limit search to. Alternative way to scope the search to specific documents.
                    - `include_full_chunk` (boolean, optional): Include full text chunk in results (default: false). When true, returns the complete text chunk along with excerpts.
                    - `excerpt_mode` (string, optional): Excerpt extraction mode (default: \"query_aware\"). Determines how excerpts are extracted from the content.
                    - `excerpt_max_chars` (integer, optional): Max length of each excerpt (120-1200, default: 500). Controls the length of each excerpt returned.
                    - `excerpt_count` (integer, optional): Number of excerpts per result (1-3, default: 2). How many excerpts to include for each result.
                    - `debug_signals` (boolean, optional): Include internal scoring signals for debugging (default: false). When true, provides additional debugging information in the response.

                    **Response Fields:**
                    - `results` (array): Top-k semantic search results
                      - `result_id` (string): Unique identifier for the result
                      - `score` (number): Final similarity score
                      - `excerpts` (array): Excerpts from the content
                        - `excerpt_text` (string): The excerpt text
                        - `excerpt_score` (number): Score for this excerpt
                        - `start_char` (number): Starting character position
                        - `end_char` (number): Ending character position
                        - `parent_chunk_id` (string): ID of the parent chunk
                      - `chunk_text` (string, optional): Full chunk text if include_full_chunk was true
                      - `source_title` (string): Title of the source document
                      - `location` (object): Location information
                        - `page` (number, optional): Page number if available
                        - `section` (string, optional): Section title if available
                      - `metadata` (object): Additional metadata
                      - `debug` (object, optional): Debug information if requested
                      - `confidence_warning` (string, optional): Confidence warning if applicable
                    - `total` (integer): Total number of results returned
                    - `index_version` (string): Active index version used
                    - `corpus_version` (string): Corpus version used
                    - `query_time_ms` (integer): Total search latency in milliseconds'''
                
                elif '/search/scopes' in path:
                    details['description'] = '''Retrieve available search scopes (collections/folders) that can be used for semantic search.

                    **Query Parameters:**
                    - `q` (string, optional): Filter scopes by name/label
                    - `types` (string, optional): Comma-separated list of types to include ('folder', 'file')
                    - `limit` (integer, optional): Maximum number of scopes to return (1-200, default: 50)

                    **Response Fields:**
                    - `scopes` (array): List of available scopes
                      - `key` (string): Unique identifier for the scope
                      - `label` (string): Human-readable name of the scope
                      - `type` (string): Type of scope ('folder' or 'file')
                      - `highlight_count` (integer, optional): Number of highlights in this scope
                      - `item_count` (integer, optional): Number of items in this scope
                      - `pdf_hash` (string, optional): Associated PDF hash (for file-type scopes)
                    - `total` (integer): Total number of scopes returned'''

# Write the enhanced spec
with open('/Users/lombi/Documents/highlights-clean/openapi_bundle_enhanced.json', 'w') as f:
    json.dump(spec, f, indent=2)