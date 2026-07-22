export {};

declare global {
  interface GooglePickerDocument {
    id: string;
    name: string;
    mimeType: string;
    sizeBytes?: number;
    resourceKey?: string;
  }

  interface GooglePickerResponse {
    action: string;
    docs?: GooglePickerDocument[];
  }

  interface GoogleOAuthTokenResponse {
    access_token?: string;
    expires_in?: number;
    error?: string;
    error_description?: string;
  }

  interface GoogleOAuthTokenClient {
    requestAccessToken(options?: { prompt?: string }): void;
  }

  interface GooglePickerDocsView {
    setIncludeFolders(value: boolean): GooglePickerDocsView;
    setSelectFolderEnabled(value: boolean): GooglePickerDocsView;
  }

  interface GooglePickerBuilder {
    addView(view: GooglePickerDocsView | string): GooglePickerBuilder;
    setOAuthToken(token: string): GooglePickerBuilder;
    setDeveloperKey(key: string): GooglePickerBuilder;
    setAppId(appId: string): GooglePickerBuilder;
    setOrigin(origin: string): GooglePickerBuilder;
    setCallback(callback: (data: GooglePickerResponse) => void): GooglePickerBuilder;
    setMaxItems(value: number): GooglePickerBuilder;
    setSelectableMimeTypes(value: string): GooglePickerBuilder;
    enableFeature(feature: string): GooglePickerBuilder;
    build(): { setVisible(value: boolean): void };
  }

  interface Window {
    gapi?: {
      load(name: string, callback: () => void): void;
    };
    google?: {
      accounts: {
        oauth2: {
          initTokenClient(config: {
            client_id: string;
            scope: string;
            callback: (response: GoogleOAuthTokenResponse) => void;
            error_callback?: (error: unknown) => void;
          }): GoogleOAuthTokenClient;
        };
      };
      picker: {
        Action: { PICKED: string; CANCEL: string; ERROR: string };
        Feature: { MULTISELECT_ENABLED: string; SUPPORT_DRIVES: string };
        ViewId: { DOCS: string };
        DocsView: new (viewId?: string) => GooglePickerDocsView;
        PickerBuilder: new () => GooglePickerBuilder;
      };
    };
  }
}
