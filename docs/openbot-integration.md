# CopilotKit OpenBot package inspection

ALVEO recognizes the public CopilotKit OpenBot 1.2.16 package format
at commit `c1c2776f1f919b26354aa0c8d7794d012fb945b0`. The app source uses the MIT
license. The upstream Intelligence service has separate license and deployment
requirements. Nightly Labs OpenBot is a different distribution. Review the
[integration audit](project/integrations.md#runtimes-openbot-and-interoperability)
and [upstream configuration guide](https://github.com/CopilotKit/OpenBot/blob/v1.2.16/docs/configuration.md).

Provide an exact upstream source checkout, a local tenant package and the
expected tenant ID.

```sh
alveo openbot inspect /absolute/package --release-checkout /absolute/openbot-v1.2.16 \
  --tenant openbot --json
alveo openbot preview /absolute/package --release-checkout /absolute/openbot-v1.2.16 \
  --tenant openbot --role documentation --json
```

Inspection reports file digests and declaration IDs. It reports empty and conditional
endpoints for owner review. The preview includes one proposed agent file, its stable
path and the digest of the observed package and generated declaration. Existing
tenant files stay in place. The command keeps connector grants out of the preview.
The [local AG-UI endpoint](sidecar.md#observe-a-project) supports authorized run
observation.

Deployment, remote registration, scoped gateway calls, approval and recovery require
the qualified CopilotKit deployment described in the
[canonical integration tasks](../specs/007-sidecar/tasks.md).
