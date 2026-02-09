
from __future__ import annotations
from langchain_openai import AzureChatOpenAI
from app.core.config import settings

# LLM compartido, sin callbacks globales ni estado mutable
llm = AzureChatOpenAI(
    api_key=settings.AZURE_OPENAI_API_KEY,
    azure_endpoint=settings.AZURE_OPENAI_ENDPOINT,
    deployment_name=settings.AZURE_OPENAI_DEPLOYMENT_NAME,  # p.ej. "gpt-4o-2024-11-20"
    api_version=settings.AZURE_OPENAI_API_VERSION,
    temperature=0.2,
    streaming=False,  # si activas True, añadiremos include_usage más adelante
)

llm_tools = AzureChatOpenAI(
    api_key=settings.AZURE_OPENAI_API_KEY,
    azure_endpoint=settings.AZURE_OPENAI_ENDPOINT,
    deployment_name=settings.AZURE_OPENAI_DEPLOYMENT_NAME_DEC,  # p.ej. "gpt-4.1-mini"
    api_version=settings.AZURE_OPENAI_API_VERSION,
    temperature=0.0,
    streaming=False,  # si activas True, añadiremos include_usage más adelante
)

  
llm_summarizer = AzureChatOpenAI(
    api_key=settings.AZURE_OPENAI_API_KEY,
    azure_endpoint=settings.AZURE_OPENAI_ENDPOINT,
    deployment_name=settings.AZURE_OPENAI_DEPLOYMENT_NAME,  # p.ej. "gpt-4o-2024-11-20"
    api_version=settings.AZURE_OPENAI_API_VERSION,
    temperature=0.0,
    streaming=False,  # si activas True, añadiremos include_usage más adelante
)

llm_dec = AzureChatOpenAI(
    api_key=settings.AZURE_OPENAI_API_KEY,
    azure_endpoint=settings.AZURE_OPENAI_ENDPOINT,
    deployment_name=settings.AZURE_OPENAI_DEPLOYMENT_NAME_DEC,  # p.ej. "gpt-4.1-mini"
    api_version=settings.AZURE_OPENAI_API_VERSION,
    temperature=0.0,
    streaming=False,
)


llm_strict = AzureChatOpenAI(
    api_key=settings.AZURE_OPENAI_API_KEY,
    azure_endpoint=settings.AZURE_OPENAI_ENDPOINT,
    deployment_name=settings.AZURE_OPENAI_DEPLOYMENT_NAME_STRICT,  # p.ej. "gpt-4o-2024-11-20"
    api_version=settings.AZURE_OPENAI_API_VERSION,
    temperature=0.0,
    streaming=False,  # si activas True, añadiremos include_usage más adelante
)


  
llm_pricing = AzureChatOpenAI(
    api_key=settings.AZURE_OPENAI_API_KEY,
    azure_endpoint=settings.AZURE_OPENAI_ENDPOINT,
    deployment_name=settings.AZURE_OPENAI_DEPLOYMENT_NAME_STRICT,  # p.ej. "gpt-4o-2024-11-20"
    api_version=settings.AZURE_OPENAI_API_VERSION,
    temperature=0.0,
    streaming=False,  # si activas True, añadiremos include_usage más adelante
    model_kwargs={
                "response_format": {"type": "json_object"}
    },
)


llm_strict_pricing = AzureChatOpenAI(
    api_key=settings.AZURE_OPENAI_API_KEY,
    azure_endpoint=settings.AZURE_OPENAI_ENDPOINT,
    deployment_name=settings.AZURE_OPENAI_DEPLOYMENT_NAME_STRICT,  # p.ej. "gpt-4o-2024-11-20"
    api_version=settings.AZURE_OPENAI_API_VERSION,
    temperature=0.0,
    streaming=False,  # si activas True, añadiremos include_usage más adelante
    model_kwargs={
                "response_format": {"type": "json_object"}
    },
)
