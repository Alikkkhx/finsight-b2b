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
    "/api/v1/branches": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Branch Directory */
        get: operations["listBranches"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/branches/{branch_id}/data-release": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Active Release */
        get: operations["readActiveBranchDataRelease"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/data-releases": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Create Release */
        post: operations["createDraftDataRelease"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/data-releases/{release_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Read Release */
        get: operations["readDraftDataRelease"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/data-releases/{release_id}/publication": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Publication */
        get: operations["readDataReleasePublication"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/data-releases/{release_id}/publish": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Publish */
        post: operations["publishDataRelease"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/data-releases/{release_id}/validate": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Validate */
        post: operations["validateDataRelease"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/data-releases/{release_id}/validation": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Read Validation */
        get: operations["readDataReleaseValidation"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/datasets/{dataset_id}/import": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Import Csv */
        post: operations["importDatasetDisbursements"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/datasets/{dataset_id}/mapping": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Read */
        get: operations["getDatasetMapping"];
        /** Save */
        put: operations["saveDatasetMapping"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/datasets/{dataset_id}/preview": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Preview */
        get: operations["previewDatasetCsv"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/datasets/{dataset_id}/quality": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Read */
        get: operations["getDatasetQuality"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/datasets/{dataset_id}/reconcile": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Reconcile */
        post: operations["reconcileDatasetDisbursements"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/datasets/{dataset_id}/validate": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Validate */
        post: operations["validateDatasetQuality"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/datasets/uploads": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Upload Dataset Csv */
        post: operations["uploadDatasetCsv"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/jobs/{job_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Read Job */
        get: operations["getJobStatus"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/users": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Read Staff */
        get: operations["listStaff"];
        put?: never;
        /** Add Staff */
        post: operations["createStaff"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/users/{user_id}/access": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /** Replace Staff Access */
        put: operations["replaceStaffAccess"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/users/{user_id}/deactivate": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Deactivate Staff Member */
        post: operations["deactivateStaff"];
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
        /** BranchDirectoryEntry */
        BranchDirectoryEntry: {
            /** Branch Code */
            branch_code: string;
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Name */
            name: string;
            /**
             * Status
             * @enum {string}
             */
            status: "active" | "inactive";
        };
        /** BranchDirectoryResponse */
        BranchDirectoryResponse: {
            /** Items */
            items: components["schemas"]["BranchDirectoryEntry"][];
            /** Next Cursor */
            next_cursor: string | null;
        };
        /** CreateStaffRequest */
        CreateStaffRequest: {
            assignment: components["schemas"]["StaffAssignment"];
            /** Email */
            email: string;
            /**
             * Password
             * Format: password
             */
            password: string;
        };
        /** CsrfResponse */
        CsrfResponse: {
            /** Csrf Token */
            csrf_token: string;
        };
        /** DataReleaseResponse */
        DataReleaseResponse: {
            applications: components["schemas"]["ReferenceFile"];
            /**
             * As Of
             * Format: date
             */
            as_of: string;
            /**
             * Branch Id
             * Format: uuid
             */
            branch_id: string;
            /**
             * Coverage Start
             * Format: date
             */
            coverage_start: string;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Created By
             * Format: uuid
             */
            created_by: string;
            disbursements: components["schemas"]["DraftDisbursements"];
            loans: components["schemas"]["ReferenceFile"];
            /**
             * Release Id
             * Format: uuid
             */
            release_id: string;
            /**
             * State
             * @enum {string}
             */
            state: "draft" | "published";
        };
        /** DraftDisbursements */
        DraftDisbursements: {
            /**
             * Dataset Version Id
             * Format: uuid
             */
            dataset_version_id: string;
            /**
             * Import Id
             * Format: uuid
             */
            import_id: string;
            /** Mapping Version */
            mapping_version: number;
        };
        /** DraftReleaseRequest */
        DraftReleaseRequest: {
            applications: components["schemas"]["ReferenceFile"];
            /**
             * As Of
             * Format: date
             */
            as_of: string;
            /**
             * Branch Id
             * Format: uuid
             */
            branch_id: string;
            /**
             * Coverage Start
             * Format: date
             */
            coverage_start: string;
            /**
             * Disbursement Import Id
             * Format: uuid
             */
            disbursement_import_id: string;
            loans: components["schemas"]["ReferenceFile"];
        };
        /** DraftReleaseResponse */
        DraftReleaseResponse: {
            applications: components["schemas"]["ReferenceFile"];
            /**
             * As Of
             * Format: date
             */
            as_of: string;
            /**
             * Branch Id
             * Format: uuid
             */
            branch_id: string;
            /**
             * Coverage Start
             * Format: date
             */
            coverage_start: string;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Created By
             * Format: uuid
             */
            created_by: string;
            disbursements: components["schemas"]["DraftDisbursements"];
            loans: components["schemas"]["ReferenceFile"];
            /**
             * Release Id
             * Format: uuid
             */
            release_id: string;
            /**
             * State
             * @constant
             */
            state: "draft";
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
        /** ImportResponse */
        ImportResponse: {
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Dataset Id
             * Format: uuid
             */
            dataset_id: string;
            /**
             * Dataset Version Id
             * Format: uuid
             */
            dataset_version_id: string;
            /**
             * Import Id
             * Format: uuid
             */
            import_id: string;
            /**
             * Mapping Id
             * Format: uuid
             */
            mapping_id: string;
            /** Mapping Version */
            mapping_version: number;
            /**
             * Report Id
             * Format: uuid
             */
            report_id: string;
            /** Row Count */
            row_count: number;
            /**
             * State
             * @constant
             */
            state: "staged";
        };
        /** JobAttemptStatus */
        JobAttemptStatus: {
            /** Error Code */
            error_code: ("SOURCE_UNAVAILABLE" | "DATASET_SOURCE_MISMATCH" | "INVALID_CSV" | "CSV_LIMIT_EXCEEDED" | "PROCESSING_TIMEOUT" | "ACCESS_DENIED" | "INTERNAL_ERROR") | null;
            /** Finished At */
            finished_at: string | null;
            /** Ordinal */
            ordinal: number;
            /**
             * Started At
             * Format: date-time
             */
            started_at: string;
            /**
             * State
             * @enum {string}
             */
            state: "running" | "succeeded" | "failed" | "cancelled";
        };
        /** JobStatus */
        JobStatus: {
            /** Attempts */
            attempts: components["schemas"]["JobAttemptStatus"][];
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Dataset Version Id
             * Format: uuid
             */
            dataset_version_id: string;
            /** Error Code */
            error_code: ("SOURCE_UNAVAILABLE" | "DATASET_SOURCE_MISMATCH" | "INVALID_CSV" | "CSV_LIMIT_EXCEEDED" | "PROCESSING_TIMEOUT" | "ACCESS_DENIED" | "INTERNAL_ERROR") | null;
            /** Finished At */
            finished_at: string | null;
            /**
             * Job Id
             * Format: uuid
             */
            job_id: string;
            /**
             * Kind
             * @constant
             */
            kind: "parse_file";
            /** Started At */
            started_at: string | null;
            /**
             * State
             * @enum {string}
             */
            state: "queued" | "running" | "succeeded" | "failed" | "cancelled";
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
        /** MappingColumn */
        MappingColumn: {
            /** Datetime Format */
            datetime_format?: ("iso8601_offset" | "iso_local" | "ru_local") | null;
            /** Decimal Separator */
            decimal_separator?: ("." | ",") | null;
            /** Source Column */
            source_column: string;
            /** Source Timezone */
            source_timezone?: ("Asia/Almaty" | "UTC") | null;
            /**
             * Target Field
             * @enum {string}
             */
            target_field: "event_key" | "loan_key" | "application_key" | "disbursement_at" | "amount" | "currency" | "status";
            /**
             * Trim
             * @default false
             */
            trim?: boolean;
        };
        /** MappingRequest */
        MappingRequest: {
            /** Columns */
            columns: components["schemas"]["MappingColumn"][];
            /**
             * Dataset Version Id
             * Format: uuid
             */
            dataset_version_id: string;
            /**
             * Delimiter
             * @enum {string}
             */
            delimiter: "comma" | "semicolon" | "tab";
            /** Expected Mapping Version */
            expected_mapping_version: number | null;
        };
        /** MappingResponse */
        MappingResponse: {
            /** Checksum */
            checksum: string;
            /** Columns */
            columns: components["schemas"]["MappingColumn"][];
            /**
             * Dataset Id
             * Format: uuid
             */
            dataset_id: string;
            /**
             * Dataset Version Id
             * Format: uuid
             */
            dataset_version_id: string;
            /**
             * Delimiter
             * @enum {string}
             */
            delimiter: "comma" | "semicolon" | "tab";
            /**
             * Mapping Id
             * Format: uuid
             */
            mapping_id: string;
            /** Mapping Version */
            mapping_version: number;
            /** Schema Version */
            schema_version: number;
        };
        /** PreviewResponse */
        PreviewResponse: {
            /** Cells Truncated */
            cells_truncated: boolean;
            /** Columns */
            columns: string[];
            /**
             * Dataset Id
             * Format: uuid
             */
            dataset_id: string;
            /**
             * Dataset Version Id
             * Format: uuid
             */
            dataset_version_id: string;
            /**
             * Delimiter
             * @enum {string}
             */
            delimiter: "comma" | "semicolon" | "tab";
            /** Row Count */
            row_count: number;
            /** Rows */
            rows: string[][] | null;
        };
        /** PublicationResponse */
        PublicationResponse: {
            /** Manifest Hash */
            manifest_hash: string;
            /** Parent Release Id */
            parent_release_id: string | null;
            /**
             * Published At
             * Format: date-time
             */
            published_at: string;
            /**
             * Published By
             * Format: uuid
             */
            published_by: string;
            release: components["schemas"]["PublishedReleaseResponse"];
            /**
             * State
             * @default published
             * @constant
             */
            state?: "published";
            /**
             * Validation Id
             * Format: uuid
             */
            validation_id: string;
        };
        /** PublishedReleaseResponse */
        PublishedReleaseResponse: {
            applications: components["schemas"]["ReferenceFile"];
            /**
             * As Of
             * Format: date
             */
            as_of: string;
            /**
             * Branch Id
             * Format: uuid
             */
            branch_id: string;
            /**
             * Coverage Start
             * Format: date
             */
            coverage_start: string;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Created By
             * Format: uuid
             */
            created_by: string;
            disbursements: components["schemas"]["DraftDisbursements"];
            loans: components["schemas"]["ReferenceFile"];
            /**
             * Release Id
             * Format: uuid
             */
            release_id: string;
            /**
             * State
             * @constant
             */
            state: "published";
        };
        /** PublishReleaseRequest */
        PublishReleaseRequest: {
            /** Parent Release Id */
            parent_release_id: string | null;
        };
        /** QualityIssue */
        QualityIssue: {
            /**
             * Code
             * @enum {string}
             */
            code: "REQUIRED_VALUE" | "INVALID_VALUE" | "DUPLICATE_EVENT_KEY";
            /**
             * Field
             * @enum {string}
             */
            field: "event_key" | "loan_key" | "application_key" | "disbursement_at" | "amount" | "currency" | "status";
            /** Row */
            row: number;
        };
        /** QualityReportResponse */
        QualityReportResponse: {
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Dataset Id
             * Format: uuid
             */
            dataset_id: string;
            /**
             * Dataset Version Id
             * Format: uuid
             */
            dataset_version_id: string;
            /** Error Count */
            error_count: number;
            /** Errors */
            errors: components["schemas"]["QualityIssue"][];
            /**
             * Mapping Id
             * Format: uuid
             */
            mapping_id: string;
            /** Mapping Version */
            mapping_version: number;
            /**
             * Report Id
             * Format: uuid
             */
            report_id: string;
            /** Row Count */
            row_count: number;
            /**
             * State
             * @enum {string}
             */
            state: "validated" | "rejected";
        };
        /** QualityRequest */
        QualityRequest: {
            /**
             * Dataset Version Id
             * Format: uuid
             */
            dataset_version_id: string;
            /** Mapping Version */
            mapping_version: number;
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
        /** ReconcileRequest */
        ReconcileRequest: {
            applications: components["schemas"]["ReferenceFile"];
            /**
             * Dataset Version Id
             * Format: uuid
             */
            dataset_version_id: string;
            /**
             * Import Id
             * Format: uuid
             */
            import_id: string;
            loans: components["schemas"]["ReferenceFile"];
        };
        /** ReconcileResponse */
        ReconcileResponse: {
            applications: components["schemas"]["ReferenceFile"];
            /**
             * Dataset Id
             * Format: uuid
             */
            dataset_id: string;
            /**
             * Dataset Version Id
             * Format: uuid
             */
            dataset_version_id: string;
            /** Disbursement Count */
            disbursement_count: number;
            /** Error Count */
            error_count: number;
            /** Errors */
            errors: components["schemas"]["ReconciliationIssue"][];
            /**
             * Import Id
             * Format: uuid
             */
            import_id: string;
            loans: components["schemas"]["ReferenceFile"];
            /** Mapping Version */
            mapping_version: number;
            /**
             * State
             * @enum {string}
             */
            state: "matched" | "rejected";
        };
        /** ReconciliationIssue */
        ReconciliationIssue: {
            /**
             * Code
             * @enum {string}
             */
            code: "APPLICATION_NOT_FOUND" | "LOAN_NOT_FOUND" | "LOAN_APPLICATION_MISMATCH";
            /**
             * Field
             * @enum {string}
             */
            field: "application_key" | "loan_key";
            /** Row */
            row: number;
            /**
             * Source
             * @enum {string}
             */
            source: "loans" | "disbursements";
        };
        /** ReferenceFile */
        ReferenceFile: {
            /**
             * Dataset Version Id
             * Format: uuid
             */
            dataset_version_id: string;
            /**
             * Delimiter
             * @enum {string}
             */
            delimiter: "comma" | "semicolon" | "tab";
        };
        /** ReleaseIssue */
        ReleaseIssue: {
            /**
             * Code
             * @enum {string}
             */
            code: "APPLICATION_NOT_FOUND" | "LOAN_NOT_FOUND" | "LOAN_APPLICATION_MISMATCH" | "REFERENCE_HEADER_MISSING" | "INVALID_REFERENCE_KEY" | "DUPLICATE_REFERENCE_KEY" | "INVALID_CSV" | "CSV_LIMIT_EXCEEDED" | "SOURCE_INTEGRITY_MISMATCH" | "MAPPING_SOURCE_COLUMN_MISSING" | "REQUIRED_VALUE" | "INVALID_VALUE" | "DUPLICATE_EVENT_KEY" | "COVERAGE_UNCONFIRMED" | "COVERAGE_PERIOD_MISMATCH" | "COVERAGE_POPULATION_MISMATCH" | "OUTSIDE_COVERAGE";
            /** Field */
            field?: ("application_key" | "loan_key" | "event_key" | "disbursement_at" | "amount" | "currency" | "status") | null;
            /** Row */
            row?: number | null;
            /**
             * Source
             * @enum {string}
             */
            source: "release" | "disbursements" | "applications" | "loans";
        };
        /** ReleaseValidationRequest */
        ReleaseValidationRequest: {
            /** Control Id */
            control_id?: string | null;
        };
        /** ReleaseValidationResponse */
        ReleaseValidationResponse: {
            /** Control Id */
            control_id: string | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Error Count */
            error_count: number;
            /** Errors */
            errors: components["schemas"]["ReleaseIssue"][];
            /** Input Checksum */
            input_checksum: string;
            release: components["schemas"]["DraftReleaseResponse"];
            /**
             * Rules Version
             * @constant
             */
            rules_version: 1;
            /**
             * State
             * @enum {string}
             */
            state: "validated" | "rejected";
            /**
             * Validation Id
             * Format: uuid
             */
            validation_id: string;
        };
        /** ReplaceStaffAccessRequest */
        ReplaceStaffAccessRequest: {
            assignment: components["schemas"]["StaffAssignment"];
            /** Expected Authorization Version */
            expected_authorization_version: string;
        };
        /** StaffAssignment */
        StaffAssignment: {
            /** Branch Ids */
            branch_ids: string[];
            /** Permissions */
            permissions: "customer_evidence:read"[];
            /** Roles */
            roles: ("organization_admin" | "bank_analyst" | "branch_manager" | "viewer")[];
            /**
             * Scope Mode
             * @enum {string}
             */
            scope_mode: "assigned" | "all";
        };
        /** StaffListResponse */
        StaffListResponse: {
            /** Items */
            items: components["schemas"]["StaffMemberResponse"][];
            /** Next Cursor */
            next_cursor: string | null;
        };
        /** StaffMemberResponse */
        StaffMemberResponse: {
            assignment: components["schemas"]["StaffAssignment"];
            /** Authorization Version */
            authorization_version: string;
            /** Email */
            email: string;
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Status
             * @enum {string}
             */
            status: "active" | "inactive";
        };
        /** StaffVersionRequest */
        StaffVersionRequest: {
            /** Expected Authorization Version */
            expected_authorization_version: string;
        };
        /** UploadResponse */
        UploadResponse: {
            /** Checksum */
            checksum: string;
            /**
             * Dataset Id
             * Format: uuid
             */
            dataset_id: string;
            /**
             * Dataset Version Id
             * Format: uuid
             */
            dataset_version_id: string;
            /** Job Id */
            job_id: string | null;
            /** Ordinal */
            ordinal: number;
            /** Size */
            size: number;
            /**
             * State
             * @default uploaded
             * @constant
             */
            state: "uploaded";
            /** Status Url */
            status_url: string | null;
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
    listBranches: {
        parameters: {
            query?: {
                after?: string | null;
                limit?: number;
            };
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
                    "application/json": components["schemas"]["BranchDirectoryResponse"];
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
    readActiveBranchDataRelease: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                branch_id: string;
            };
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
                    "application/json": components["schemas"]["PublicationResponse"];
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
            /** @description Conflict */
            409: {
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
                    /** @description Seconds before retry */
                    "Retry-After"?: number;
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
    createDraftDataRelease: {
        parameters: {
            query?: never;
            header: {
                "Idempotency-Key": string;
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
                "application/json": components["schemas"]["DraftReleaseRequest"];
            };
        };
        responses: {
            /** @description OK */
            200: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Successful Response */
            201: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description URL of the stored draft */
                    Location?: string;
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DraftReleaseResponse"];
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
            /** @description Conflict */
            409: {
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
    readDraftDataRelease: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                release_id: string;
            };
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
                    "application/json": components["schemas"]["DataReleaseResponse"];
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
    readDataReleasePublication: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                release_id: string;
            };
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
                    "application/json": components["schemas"]["PublicationResponse"];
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
            /** @description Conflict */
            409: {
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
                    /** @description Seconds before retry */
                    "Retry-After"?: number;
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
    publishDataRelease: {
        parameters: {
            query?: never;
            header: {
                "Idempotency-Key": string;
                /** @description Exact configured origin; the browser supplies this header. */
                Origin: string;
                /** @description Signed token returned by getAuthCsrf; must match the CSRF cookie. */
                "X-CSRF-Token": string;
            };
            path: {
                release_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PublishReleaseRequest"];
            };
        };
        responses: {
            /** @description OK */
            200: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Successful Response */
            201: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    Location?: string;
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PublicationResponse"];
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
            /** @description Conflict */
            409: {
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
                    /** @description Seconds before retry */
                    "Retry-After"?: number;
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
    validateDataRelease: {
        parameters: {
            query?: never;
            header: {
                /** @description Exact configured origin; the browser supplies this header. */
                Origin: string;
                /** @description Signed token returned by getAuthCsrf; must match the CSRF cookie. */
                "X-CSRF-Token": string;
            };
            path: {
                release_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ReleaseValidationRequest"];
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
                    "application/json": components["schemas"]["ReleaseValidationResponse"];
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
            /** @description Conflict */
            409: {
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
    readDataReleaseValidation: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                release_id: string;
            };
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
                    "application/json": components["schemas"]["ReleaseValidationResponse"];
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
            /** @description Conflict */
            409: {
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
    importDatasetDisbursements: {
        parameters: {
            query?: never;
            header: {
                /** @description Exact configured origin; the browser supplies this header. */
                Origin: string;
                /** @description Signed token returned by getAuthCsrf; must match the CSRF cookie. */
                "X-CSRF-Token": string;
            };
            path: {
                dataset_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["QualityRequest"];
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
                    "application/json": components["schemas"]["ImportResponse"];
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
            /** @description Conflict */
            409: {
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
    getDatasetMapping: {
        parameters: {
            query: {
                /** @description Exact dataset version. */
                dataset_version_id: string;
                mapping_version: number;
            };
            header?: never;
            path: {
                dataset_id: string;
            };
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
                    "application/json": components["schemas"]["MappingResponse"];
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
            /** @description Conflict */
            409: {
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
    saveDatasetMapping: {
        parameters: {
            query?: never;
            header: {
                /** @description Exact configured origin; the browser supplies this header. */
                Origin: string;
                /** @description Signed token returned by getAuthCsrf; must match the CSRF cookie. */
                "X-CSRF-Token": string;
            };
            path: {
                dataset_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["MappingRequest"];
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
                    "application/json": components["schemas"]["MappingResponse"];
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
            /** @description Conflict */
            409: {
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
    previewDatasetCsv: {
        parameters: {
            query: {
                /** @description Exact dataset version to read. */
                dataset_version_id: string;
                /** @description Explicit CSV delimiter. */
                delimiter: "comma" | "semicolon" | "tab";
            };
            header?: never;
            path: {
                dataset_id: string;
            };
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
                    "application/json": components["schemas"]["PreviewResponse"];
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
            /** @description Conflict */
            409: {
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
                    /** @description Seconds before retrying. */
                    "Retry-After"?: number;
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
    getDatasetQuality: {
        parameters: {
            query: {
                /** @description Exact dataset version. */
                dataset_version_id: string;
                mapping_version: number;
            };
            header?: never;
            path: {
                dataset_id: string;
            };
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
                    "application/json": components["schemas"]["QualityReportResponse"];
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
            /** @description Conflict */
            409: {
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
    reconcileDatasetDisbursements: {
        parameters: {
            query?: never;
            header: {
                /** @description Exact configured origin; the browser supplies this header. */
                Origin: string;
                /** @description Signed token returned by getAuthCsrf; must match the CSRF cookie. */
                "X-CSRF-Token": string;
            };
            path: {
                dataset_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ReconcileRequest"];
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
                    "application/json": components["schemas"]["ReconcileResponse"];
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
            /** @description Conflict */
            409: {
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
    validateDatasetQuality: {
        parameters: {
            query?: never;
            header: {
                /** @description Exact configured origin; the browser supplies this header. */
                Origin: string;
                /** @description Signed token returned by getAuthCsrf; must match the CSRF cookie. */
                "X-CSRF-Token": string;
            };
            path: {
                dataset_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["QualityRequest"];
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
                    "application/json": components["schemas"]["QualityReportResponse"];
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
            /** @description Conflict */
            409: {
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
    uploadDatasetCsv: {
        parameters: {
            query: {
                /** @description Branch that owns the dataset. */
                branch_id: string;
                /** @description Existing dataset for a new version. */
                dataset_id?: string | null;
                /** @description Delimiter for the background parse. */
                delimiter?: "comma" | "semicolon" | "tab";
                /** @description CSV basename ending in .csv, without directories. */
                file_name: string;
                kind: "applications" | "decisions" | "loans" | "disbursements" | "loan_snapshots" | "customer_loan_links" | "customer_segments" | "payment_schedules" | "payment_obligations" | "payments" | "payment_allocations" | "kpi_targets";
            };
            header: {
                "Idempotency-Key": string;
                /** @description Exact configured origin; the browser supplies this header. */
                Origin: string;
                /** @description Signed token returned by getAuthCsrf; must match the CSRF cookie. */
                "X-CSRF-Token": string;
            };
            path?: never;
            cookie?: never;
        };
        /** @description Raw UTF-8 CSV bytes. The maximum upload size is 25 MiB. */
        requestBody: {
            content: {
                "text/csv": string;
            };
        };
        responses: {
            /** @description OK */
            200: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Successful Response */
            201: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["UploadResponse"];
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
            /** @description Request Timeout */
            408: {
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
            /** @description Conflict */
            409: {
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
            /** @description Unsupported Media Type */
            415: {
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
    getJobStatus: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
            };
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
                    "application/json": components["schemas"]["JobStatus"];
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
    listStaff: {
        parameters: {
            query?: {
                after?: string | null;
                limit?: number;
            };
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
                    "application/json": components["schemas"]["StaffListResponse"];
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
    createStaff: {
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
                "application/json": components["schemas"]["CreateStaffRequest"];
            };
        };
        responses: {
            /** @description OK */
            200: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Successful Response */
            201: {
                headers: {
                    /** @description Responses must not be cached. */
                    "Cache-Control"?: "no-store";
                    /** @description Server-generated correlation identifier. */
                    "X-Request-ID"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["StaffMemberResponse"];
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
            /** @description Conflict */
            409: {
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
    replaceStaffAccess: {
        parameters: {
            query?: never;
            header: {
                /** @description Exact configured origin; the browser supplies this header. */
                Origin: string;
                /** @description Signed token returned by getAuthCsrf; must match the CSRF cookie. */
                "X-CSRF-Token": string;
            };
            path: {
                user_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ReplaceStaffAccessRequest"];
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
                    "application/json": components["schemas"]["StaffMemberResponse"];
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
            /** @description Staff member was not found in the authenticated organization. */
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
            /** @description Conflict */
            409: {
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
    deactivateStaff: {
        parameters: {
            query?: never;
            header: {
                /** @description Exact configured origin; the browser supplies this header. */
                Origin: string;
                /** @description Signed token returned by getAuthCsrf; must match the CSRF cookie. */
                "X-CSRF-Token": string;
            };
            path: {
                user_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["StaffVersionRequest"];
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
                    "application/json": components["schemas"]["StaffMemberResponse"];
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
            /** @description Staff member was not found in the authenticated organization. */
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
            /** @description Conflict */
            409: {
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
