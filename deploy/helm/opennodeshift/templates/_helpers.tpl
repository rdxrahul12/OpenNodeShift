{{- define "onds.name" -}}
{{- default .Chart.Name .Values.nameOverride | trunc 63 | trimSuffix "-" -}}
{{- end -}}

{{- define "onds.fullname" -}}
{{- printf "%s-%s" .Release.Name (include "onds.name" .) | trunc 63 | trimSuffix "-" -}}
{{- end -}}

{{- define "onds.labels" -}}
app.kubernetes.io/name: {{ include "onds.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
{{- end -}}

{{- define "onds.secretName" -}}
{{- if .Values.existingSecret -}}{{ .Values.existingSecret }}{{- else -}}{{ include "onds.fullname" . }}-secrets{{- end -}}
{{- end -}}
