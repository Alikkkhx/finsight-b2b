/** Generated from FastAPI. Do not edit; run pnpm contracts:generate. */
export interface paths {
    "/api/v1/auth/csrf": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Csrf */
        get: operations["getAuthCsrf"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/login": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Password Login */
        post: operations["loginWithPassword"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/logout": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Logout */
        post: operations["logoutAuthSession"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/me": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Me */
        get: operations["getAuthenticatedIdentity"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/refresh": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Refresh */
        post: operations["refreshAuthSession"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/health/live": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Live */
        get: operations["health_live"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/health/ready": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Ready */
        get: operations["health_ready"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
}
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
        /** AuthResponse */
        AuthResponse: {
            /**
             * Status
             * @enum {string}
             */
            status: "authenticated" | "logged_out";
        };
        /** CsrfResponse */
        CsrfResponse: {
            /** Csrf Token */
            csrf_token: string;
        };
        /** ErrorResponse */
        ErrorResponse: {
            /** Code */
            code: string;
            /** Details */
            details: string[];
            /** Message */
            message: string;
            /**
             * Request Id
             * Format: uuid
             */
            request_id: string;
        };
        /** IdentityResponse */
        IdentityResponse: {
            /** Authorization Version */
            authorization_version: number;
            /** Branch Ids */
            branch_ids: string[];
            /**
             * Organization Id
             * Format: uuid
             */
            organization_id: string;
            /** Permissions */
            permissions: string[];
            /** Roles */
            roles: ("organization_admin" | "bank_analyst" | "branch_manager" | "viewer")[];
            /**
             * User Id
             * Format: uuid
             */
            user_id: string;
        };
        /** LiveResponse */
        LiveResponse: {
            /**
             * Status
             * @default alive
             * @constant
             */
            status: "alive";
        };
        /** LoginRequest */
        LoginRequest: {
            /** Email */
            email: string;
            /** Organization Slug */
            organization_slug: string;
            /**
             * Password
             * Format: password
             */
            password: string;
        };
        /** ReadyChecks */
        ReadyChecks: {
            /**
             * Postgresql
             * @constant
             */
            postgresql: "up";
            /**
             * Redis
             * @constant
             */
            redis: "up";
            /**
             * S3
             * @constant
             */
            s3: "up";
        };
        /** ReadyResponse */
        ReadyResponse: {
            checks: components["schemas"]["ReadyChecks"];
            /**
             * Status
             * @default ready
             * @constant
             */
            status: "ready";
        };
    };
    responses: never;
    parameters: never;
    requestBodies: never;
    headers: never;
    pathItems: never;
}
export type $defs = Record<string, never>;
export interface operations {
    getAuthCsrf: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CsrfResponse"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Method Not Allowed */
            405: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Content Too Large */
            413: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    loginWithPassword: {
        parameters: {
            query?: never;
            header: {
                /** @description Exact configured origin; the browser supplies this header. */
                Origin: string;
                /** @description Signed token returned by getAuthCsrf; must match the CSRF cookie. */
                "X-CSRF-Token": string;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["LoginRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AuthResponse"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Method Not Allowed */
            405: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Content Too Large */
            413: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    logoutAuthSession: {
        parameters: {
            query?: never;
            header: {
                /** @description Exact configured origin; the browser supplies this header. */
                Origin: string;
                /** @description Signed token returned by getAuthCsrf; must match the CSRF cookie. */
                "X-CSRF-Token": string;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AuthResponse"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Method Not Allowed */
            405: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Content Too Large */
            413: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    getAuthenticatedIdentity: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IdentityResponse"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Method Not Allowed */
            405: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Content Too Large */
            413: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    refreshAuthSession: {
        parameters: {
            query?: never;
            header: {
                /** @description Exact configured origin; the browser supplies this header. */
                Origin: string;
                /** @description Signed token returned by getAuthCsrf; must match the CSRF cookie. */
                "X-CSRF-Token": string;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AuthResponse"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Method Not Allowed */
            405: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Content Too Large */
            413: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Too Many Requests */
            429: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    health_live: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LiveResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Method Not Allowed */
            405: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    health_ready: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ReadyResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Method Not Allowed */
            405: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
}
