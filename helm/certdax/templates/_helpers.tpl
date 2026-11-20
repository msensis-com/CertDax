{{/*
Expand the name of the chart.
*/}}
{{- define "certdax.name" -}}
{{- default .Chart.Name .Values.nameOverride | trunc 63 | trimSuffix "-" }}
{{- end }}

{{/*
Create a default fully qualified app name.
*/}}
{{- define "certdax.fullname" -}}
{{- if .Values.fullnameOverride }}
{{- .Values.fullnameOverride | trunc 63 | trimSuffix "-" }}
{{- else }}
{{- $name := default .Chart.Name .Values.nameOverride }}
{{- if contains $name .Release.Name }}
{{- .Release.Name | trunc 63 | trimSuffix "-" }}
{{- else }}
{{- printf "%s-%s" .Release.Name $name | trunc 63 | trimSuffix "-" }}
{{- end }}
{{- end }}
{{- end }}

{{/*
Common labels
*/}}
{{- define "certdax.labels" -}}
helm.sh/chart: {{ include "certdax.name" . }}-{{ .Chart.Version | replace "+" "_" }}
{{ include "certdax.selectorLabels" . }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
{{- end }}

{{/*
Selector labels (base — use component-specific variants below)
*/}}
{{- define "certdax.selectorLabels" -}}
app.kubernetes.io/name: {{ include "certdax.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end }}

{{/*
Backend selector labels
*/}}
{{- define "certdax.backendSelectorLabels" -}}
{{ include "certdax.selectorLabels" . }}
app.kubernetes.io/component: backend
{{- end }}

{{/*
Frontend selector labels
*/}}
{{- define "certdax.frontendSelectorLabels" -}}
{{ include "certdax.selectorLabels" . }}
app.kubernetes.io/component: frontend
{{- end }}

{{/*
PostgreSQL selector labels
*/}}
{{- define "certdax.postgresqlSelectorLabels" -}}
{{ include "certdax.selectorLabels" . }}
app.kubernetes.io/component: postgresql
{{- end }}

{{/*
ACME-server selector labels (RFC 0002)
*/}}
{{- define "certdax.acmeServerSelectorLabels" -}}
{{ include "certdax.selectorLabels" . }}
app.kubernetes.io/component: acme-server
{{- end }}

{{/*
Service account name
*/}}
{{- define "certdax.serviceAccountName" -}}
{{- if .Values.serviceAccount.create }}
{{- default (include "certdax.fullname" .) .Values.serviceAccount.name }}
{{- else }}
{{- default "default" .Values.serviceAccount.name }}
{{- end }}
{{- end }}

{{/*
PostgreSQL host
*/}}
{{- define "certdax.postgresqlHost" -}}
{{- printf "%s-postgresql" (include "certdax.fullname" .) }}
{{- end }}

{{/*
Database URL — built-in PostgreSQL or external
*/}}
{{- define "certdax.databaseUrl" -}}
{{- if .Values.postgresql.enabled }}
{{- printf "postgresql+psycopg://%s:$(DB_PASSWORD)@%s:5432/%s" .Values.postgresql.auth.username (include "certdax.postgresqlHost" .) .Values.postgresql.auth.database }}
{{- else }}
{{- .Values.certdax.externalDatabaseUrl }}
{{- end }}
{{- end }}

{{/*
Secret name that holds certdax credentials
*/}}
{{- define "certdax.secretName" -}}
{{- if .Values.certdax.existingSecret }}
{{- .Values.certdax.existingSecret }}
{{- else }}
{{- printf "%s-secrets" (include "certdax.fullname" .) }}
{{- end }}
{{- end }}

{{/*
Secret name that holds the PostgreSQL password
*/}}
{{- define "certdax.postgresqlSecretName" -}}
{{- if .Values.postgresql.auth.existingSecret }}
{{- .Values.postgresql.auth.existingSecret }}
{{- else }}
{{- printf "%s-postgresql" (include "certdax.fullname" .) }}
{{- end }}
{{- end }}

{{/*
Public URL — derived from ingress settings
*/}}
{{- define "certdax.publicUrl" -}}
{{- if and .Values.ingress.enabled .Values.ingress.tls.enabled }}
{{- printf "https://%s" .Values.ingress.host }}
{{- else if .Values.ingress.enabled }}
{{- printf "http://%s" .Values.ingress.host }}
{{- else }}
{{- printf "http://%s-frontend" (include "certdax.fullname" .) }}
{{- end }}
{{- end }}

{{/*
OpenBao selector labels
*/}}
{{- define "certdax.openbaoSelectorLabels" -}}
{{ include "certdax.selectorLabels" . }}
app.kubernetes.io/component: openbao
{{- end }}

{{/*
OpenBao base name (StatefulSet, ServiceAccount, headless Service)
*/}}
{{- define "certdax.openbaoFullname" -}}
{{- printf "%s-openbao" (include "certdax.fullname" .) }}
{{- end }}

{{/*
Address used by clients (backend + bootstrap Job) to reach OpenBao.
When ``openbao.enabled=false`` this is ``openbao.externalAddr``;
otherwise the in-cluster ClusterIP service.
*/}}
{{- define "certdax.vaultAddr" -}}
{{- if .Values.openbao.enabled }}
{{- printf "http://%s:%d" (include "certdax.openbaoFullname" .) (int .Values.openbao.service.port) }}
{{- else }}
{{- required "openbao.externalAddr is required when openbao.enabled=false" .Values.openbao.externalAddr }}
{{- end }}
{{- end }}

{{/*
Name of the Secret that holds OpenBao init keys + root token.
*/}}
{{- define "certdax.openbaoKeysSecretName" -}}
{{- default (printf "%s-openbao-keys" (include "certdax.fullname" .)) .Values.openbao.init.secretName }}
{{- end }}

{{/*
ServiceAccount used by the Vault bootstrap Job. Distinct from the
backend SA so we can grant it Secret-write rights on the keys
secret without widening the backend SA's permissions.
*/}}
{{- define "certdax.openbaoBootstrapSAName" -}}
{{- printf "%s-openbao-bootstrap" (include "certdax.fullname" .) }}
{{- end }}


{{/*
DNS SANs for the frontend server cert, also the allowed names of the
pki_internal "frontend" role (bootstrap job). Includes the agent
hostname when the agent LoadBalancer Service is enabled, so agents that
dial that name pass hostname verification.
*/}}
{{- define "certdax.frontendAltNames" -}}
{{- $names := list "frontend" "frontend.certdax.internal" "localhost" (.Values.ingress.host | default "localhost") }}
{{- if and .Values.agentService.enabled .Values.agentService.hostname }}
{{- $names = append $names .Values.agentService.hostname }}
{{- end }}
{{- join "," (uniq $names) }}
{{- end }}

{{/*
IP SANs for the frontend server cert: loopback plus the agent
LoadBalancer IP, so agents can dial the MetalLB IP directly.
*/}}
{{- define "certdax.frontendIpSans" -}}
{{- $ips := list "127.0.0.1" }}
{{- if and .Values.agentService.enabled .Values.agentService.loadBalancerIP }}
{{- $ips = append $ips .Values.agentService.loadBalancerIP }}
{{- end }}
{{- join "," (uniq $ips) }}
{{- end }}

{{/*
URL agents use for the mTLS control plane when the agent Service is
enabled: https://<hostname or LoadBalancer IP>:<port>. Empty otherwise.
*/}}
{{- define "certdax.agentUrl" -}}
{{- if .Values.agentService.enabled }}
{{- $host := .Values.agentService.hostname | default .Values.agentService.loadBalancerIP }}
{{- if $host }}
{{- printf "https://%s:%v" $host .Values.agentService.port }}
{{- end }}
{{- end }}
{{- end }}

{{/*
Image reference for a CertDax image. An empty tag defaults to
"v<Chart appVersion>", the release this chart was published with
(versions.yaml `certdax`), so chart and images never drift apart.
Usage: {{ include "certdax.appImage" (dict "image" .Values.backend.image "root" .) }}
*/}}
{{- define "certdax.appImage" -}}
{{- $tag := .image.tag | default (printf "v%s" .root.Chart.AppVersion) -}}
{{- printf "%s:%s" .image.repository $tag -}}
{{- end }}

{{/*
Utility image (busybox) for small helper containers.
*/}}
{{- define "certdax.utilityImage" -}}
{{- printf "%s:%s" .Values.utilityImage.repository (.Values.utilityImage.tag | toString) -}}
{{- end }}

{{/*
Database connection env vars, shared by the backend and the OpenBao
audit-shipper sidecar.
*/}}
{{- define "certdax.databaseEnv" -}}
{{- if .Values.postgresql.enabled }}
- name: DB_PASSWORD
  valueFrom:
    secretKeyRef:
      name: {{ include "certdax.postgresqlSecretName" . }}
      key: {{ .Values.postgresql.auth.existingSecretKey | default "postgresql-password" }}
- name: DATABASE_URL
  value: {{ include "certdax.databaseUrl" . | quote }}
{{- else }}
- name: DATABASE_URL
  value: {{ .Values.certdax.externalDatabaseUrl | quote }}
{{- end }}
{{- end }}
