package code_analysis.kubernetes

import rego.v1

pod_spec := input.spec if input.kind == "Pod"

pod_spec := input.spec.template.spec if {
	input.kind in {"DaemonSet", "Deployment", "Job", "ReplicaSet", "ReplicationController", "StatefulSet"}
}

pod_spec := input.spec.jobTemplate.spec.template.spec if input.kind == "CronJob"

resource := sprintf("%s/%s/%s", [
	input.kind,
	object.get(input, ["metadata", "namespace"], "default"),
	object.get(input, ["metadata", "name"], "<unnamed>"),
])

deny contains finding if {
	some collection in {"containers", "initContainers", "ephemeralContainers"}
	some container in object.get(pod_spec, collection, [])
	container.securityContext.privileged == true
	finding := {
		"msg": "Container explicitly requests privileged mode.",
		"rule": "privileged-container",
		"resource": resource,
		"scope": sprintf("%s/%s", [collection, container.name]),
	}
}

deny contains finding if {
	some field in {"hostIPC", "hostPID"}
	pod_spec[field] == true
	finding := {
		"msg": "Pod explicitly requests access to a host IPC or PID namespace.",
		"rule": "host-namespace",
		"resource": resource,
		"scope": field,
	}
}
