#!/usr/bin/env python3
import json

# Load the current OpenAPI spec
with open('/Users/lombi/Documents/highlights-clean/openapi_bundle.json', 'r') as f:
    spec = json.load(f)

# Enhanced description for scope_keys parameter
if 'paths' in spec and '/api/semantic-search/search' in spec['paths']:
    if 'post' in spec['paths']['/api/semantic-search/search']:
        endpoint = spec['paths']['/api/semantic-search/search']['post']
        
        # Update the description with more specific information
        endpoint['description'] = '''Advanced semantic search endpoint that finds semantically similar content across documents.
        
        **Request Body Parameters:**
        - `query` (string, required): The search query in natural language. This is the main search term or phrase you want to find semantically similar content for.
        - `top_k` (integer, optional): Maximum number of results to return (1-50, default: 10). Controls how many results are returned in the response.
        - `scope_keys` (array[string], optional): Specific collections/folders to search within. These are unique identifiers for document collections that limit your search to specific groups of documents. You can obtain valid scope keys from the /api/search/scopes endpoint (for processed PDF collections) or /api/zotero/tree endpoint (for Zotero collections). If not provided, searches across ALL available documents.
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
        - `query_time_ms` (integer): Total search latency in milliseconds
        
        Requires at least one scope_key if no source_ids are provided.'''

# Also update the search endpoint that uses scope_keys
if 'paths' in spec and '/api/search' in spec['paths']:
    if 'get' in spec['paths']['/api/search']:
        endpoint = spec['paths']['/api/search']['get']
        if 'description' in endpoint:
            # Replace the generic scope_keys description with a more specific one
            endpoint['description'] = endpoint['description'].replace(
                'Lista CSV de scope_keys para limitar el scope',
                'Lista CSV de scope_keys para limitar el scope. Estos son identificadores únicos para colecciones de documentos que limitan la búsqueda a grupos específicos de documentos. Puedes obtener scope keys válidos del endpoint /api/search/scopes (para colecciones de PDF procesados) o /api/zotero/tree (para colecciones de Zotero).'
            )

# Write the enhanced spec
with open('/Users/lombi/Documents/highlights-clean/openapi_bundle.json', 'w') as f:
    json.dump(spec, f, indent=2)