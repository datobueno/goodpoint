#!/usr/bin/env python3
import json

# Load the current OpenAPI spec
with open('/Users/lombi/Documents/highlights-clean/openapi_bundle_fixed.json', 'r') as f:
    spec = json.load(f)

# Enhance the semantic search endpoint with proper documentation
if 'paths' in spec and '/api/semantic-search/search' in spec['paths']:
    if 'post' in spec['paths']['/api/semantic-search/search']:
        endpoint = spec['paths']['/api/semantic-search/search']['post']
        
        # Update summary and description
        endpoint['summary'] = 'Advanced semantic search endpoint'
        endpoint['description'] = '''Advanced semantic search endpoint that finds semantically similar content across documents.
        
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
        - `query_time_ms` (integer): Total search latency in milliseconds
        
        Requires at least one scope_key if no source_ids are provided.'''

# Enhance search scopes endpoint
if 'paths' in spec and '/api/search/scopes' in spec['paths']:
    if 'get' in spec['paths']['/api/search/scopes']:
        endpoint = spec['paths']['/api/search/scopes']['get']
        endpoint['summary'] = 'Retrieve available search scopes'
        endpoint['description'] = '''Retrieve available search scopes (collections/folders) that can be used for semantic search.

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

# Enhance zotero tree endpoint
if 'paths' in spec and '/api/zotero/tree' in spec['paths']:
    if 'get' in spec['paths']['/api/zotero/tree']:
        endpoint = spec['paths']['/api/zotero/tree']['get']
        endpoint['summary'] = 'Retrieve Zotero collection tree'
        endpoint['description'] = '''Retrieve the hierarchical tree structure of Zotero collections and items.

        This endpoint returns a tree structure where you can identify collection keys to use as scopes for semantic search.

        **Response Fields:**
        - `status` (string): Current status of Zotero integration ('connected', 'disconnected', etc.)
        - `last_synced_at` (string, optional): Timestamp of last successful sync
        - `nodes` (array): Hierarchical tree nodes
          - `key` (string): Unique identifier for the node (this is what you use as scope_key)
          - `name` (string): Name of the collection or title of the item
          - `type` (string): Type of node ('collection' or 'item')
          - `highlight_count` (integer): Number of highlights associated with this node
          - `item_count` (integer, collection only): Number of items in the collection
          - `processed_item_count` (integer, collection only): Number of items with processed attachments
          - `children` (array, collection only): Sub-items within the collection
          - `pdf_hash` (string, item only): Hash of the attached PDF if available
          - `attachment_key` (string, item only): Key of the PDF attachment
          - `has_pdf_attachment` (boolean, item only): Whether the item has a PDF attachment
          - `processing_status` (string, item only): Status of PDF processing

        Use the 'key' from nodes where 'type': 'collection' as scope_keys in semantic search.'''

# Enhance source list endpoint
if 'paths' in spec and '/api/source/list' in spec['paths']:
    if 'get' in spec['paths']['/api/source/list']:
        endpoint = spec['paths']['/api/source/list']['get']
        endpoint['summary'] = 'Retrieve list of processed sources'
        endpoint['description'] = '''Retrieve the list of all processed sources (PDFs) in the system.

        This endpoint returns information about all PDFs that have been processed and their associated metadata.

        **Response Fields:**
        - `sources` (array): List of processed sources
          - `pdf_hash` (string, optional): MD5 hash of the PDF file
          - `source` (string): Name/filename of the source PDF
          - `highlight_count` (integer): Number of highlights extracted from this source
          - `title` (string, optional): Bibliographic title if available
          - `year` (integer, optional): Publication year if available
          - `metadata_status` (string, optional): Status of metadata extraction ('complete', 'pending', etc.)

        This endpoint is useful for understanding what documents are available for search and for getting pdf_hash values to use in other endpoints.'''

# Write the enhanced spec
with open('/Users/lombi/Documents/highlights-clean/openapi_bundle.json', 'w') as f:
    json.dump(spec, f, indent=2)