/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Base URL of the Lit Home API, e.g. the SAM stack's ApiUrl output. */
  readonly VITE_API_URL?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
