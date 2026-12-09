# 部署说明 — AI化营销场景识别 · 互动版

在**客户自己的 GCP 项目**里部署私有 Cloud Run，再用**这次部署得到的服务地址**生成 Agent Card，注册到客户的 Gemini Enterprise，并设为组织内可见。

在目录 `aidea-scenario-interactive/` 下执行。项目、区域、GE 门户从 `workshop-context/environment.md` 读取。教学环境 `data-test-me` 上的 revision `aidea-scenario-agent-00019-qdx`（当时 100% 流量）只说明这套源码对照过的版本，不作为客户后端，也不要把它的地址写进 Agent Card。

客户安装只部署这两个私有服务并完成注册，不跑 pytest、单元测试、对话冒烟或反复验证。没有实际做过的检查不要写成通过。

## 0. 变量

```bash
export PROJECT_ID=<客户部署 Cloud Run 的 GCP 项目>
export REGION=<客户区域>
export GE_PROJECT_ID=<客户 GE 应用所在项目；与 Cloud Run 同项目时填同一个>
export PROJECT_NUMBER=$(gcloud projects describe "$PROJECT_ID" --format='value(projectNumber)')
export GE_PROJECT_NUMBER=$(gcloud projects describe "$GE_PROJECT_ID" --format='value(projectNumber)')
export GE_LOCATION=global                 # 以客户 GE 控制台为准：global | us | eu
export GE_ENGINE_ID=<客户 GE app / Engine ID>
export AGENT_SVC=aidea-scenario-agent
export PPT_SVC=aidea-ppt-renderer
export AGENT_SA=aidea-agent-sa
export PPT_SA=aidea-ppt-sa
export AIDEA_GCS_BUCKET=<桶名，可选，仅签名 URL 兜底时需要>
```

不要设置 `MODEL`。客户没有指定型号时，部署命令不传 `MODEL`，服务只使用这个项目自己列出来的 Gemini。某个已列出的型号返回找不到或没有权限时，再试列表里的下一个。项目读不到模型列表，或列表里没有可用的 Gemini 时，服务会停下并提示在本项目开通 Vertex Gemini。客户已经指定了某一个型号时，才在第 4 节的环境变量里加上 `MODEL=<该型号>`，服务会沿用这个值。不要为了换型号改 Cloud Run 所在项目，也不要跨项目改 IAM 或借用别的项目的 Vertex。

`REGION` 是客户的 Cloud Run 区域，写入 `GOOGLE_CLOUD_LOCATION`。有的 Gemini 发布模型只在 `global` 端点提供。服务在配置区域遇到「发布模型找不到或没有权限」时，会再用同一项目的 `global` 端点重试。Cloud Run 区域保持客户区域。不要为了确认型号去调用模型或反复验证。

## 1. 要开启的 API

```bash
gcloud services enable aiplatform.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com \
  run.googleapis.com logging.googleapis.com discoveryengine.googleapis.com storage.googleapis.com \
  iam.googleapis.com iamcredentials.googleapis.com --project "$PROJECT_ID"
```

GE 应用在另一个项目时，在 `GE_PROJECT_ID` 上也启用 `discoveryengine.googleapis.com`。

## 2. 服务账号和权限

| 主体 | 角色 | 范围 | 用途 |
|---|---|---|---|
| 部署并注册的人 | Discovery Engine Admin（`roles/discoveryengine.admin`），以及 Cloud Run 部署所需角色（如 `roles/run.admin`、`roles/iam.serviceAccountUser`、`roles/cloudbuild.builds.editor`、`roles/artifactregistry.admin`） | 对应项目 | 部署和注册 |
| `aidea-agent-sa` | `roles/aiplatform.user` | Cloud Run 项目 | 调用 Vertex Gemini（含 Google Search grounding） |
| `aidea-agent-sa` | `roles/run.invoker` | 只授予 `aidea-ppt-renderer` | 用 ID token 调用私有渲染服务 |
| `aidea-agent-sa` | `roles/storage.objectUser` | 只授予签名 URL 用的桶（可选） | 上传 PPTX 并签名 |
| `aidea-agent-sa` | `roles/iam.serviceAccountTokenCreator` | 只授予它自己（可选） | Cloud Run 上用 signBlob 签 URL |
| `aidea-ppt-sa` | 无 | — | 渲染器不访问其他 GCP 资源 |
| GE 项目的 Discovery Engine 服务代理 `service-$GE_PROJECT_NUMBER@gcp-sa-discoveryengine.iam.gserviceaccount.com` | `roles/run.invoker` | 只授予 `aidea-scenario-agent` | GE 用 OIDC 调用客户这套私有 Cloud Run |

```bash
gcloud iam service-accounts create $AGENT_SA --project "$PROJECT_ID" --display-name "AIDEA agent"
gcloud iam service-accounts create $PPT_SA   --project "$PROJECT_ID" --display-name "AIDEA PPT renderer"
AGENT_SA_EMAIL=$AGENT_SA@$PROJECT_ID.iam.gserviceaccount.com
PPT_SA_EMAIL=$PPT_SA@$PROJECT_ID.iam.gserviceaccount.com

gcloud projects add-iam-policy-binding "$PROJECT_ID" \
  --member="serviceAccount:$AGENT_SA_EMAIL" --role="roles/aiplatform.user"
```

服务账号已存在就复用，不要为了重跑删掉别人的账号。`--source` 构建若报 Cloud Build 服务账号缺权限，按报错补 `roles/cloudbuild.builds.builder` 等后再部署。

Discovery Engine 服务代理有时要先调用一次 Discovery Engine API 才会出现。绑定失败时，先在 GE 项目列出 engines，再重试 `add-iam-policy-binding`。

## 3. 部署渲染服务（私有）

方案或 PPT 需要这个服务，和 Agent 一起部署。这一步失败就记入剩余事项，不要改用对话冒烟来决定是否部署；没有部署成功时不要把 PPT 写成可用。

```bash
cd ppt_service
gcloud run deploy $PPT_SVC --source . --project "$PROJECT_ID" --region "$REGION" \
  --service-account "$PPT_SA_EMAIL" --no-allow-unauthenticated \
  --memory 1Gi --cpu 1 --timeout 120 --max-instances 2 --concurrency 4
PPT_URL=$(gcloud run services describe $PPT_SVC --project "$PROJECT_ID" --region "$REGION" --format='value(status.url)')

gcloud run services add-iam-policy-binding $PPT_SVC --project "$PROJECT_ID" --region "$REGION" \
  --member="serviceAccount:$AGENT_SA_EMAIL" --role="roles/run.invoker"
cd ..
```

## 4. 部署 agent（私有）

默认会话在内存里，所以保持 `--max-instances 1`。改成共享后端（例如 `AIDEA_STATE_BACKEND=gcs`）之前不要提高实例数，否则会话会串到别的实例上。还没有 `PPT_URL` 时，先去掉 `PPT_SERVICE_URL`，并在交付结果里标明 PPT 未接通。

```bash
cd agent
gcloud run deploy $AGENT_SVC --source . --project "$PROJECT_ID" --region "$REGION" \
  --service-account "$AGENT_SA_EMAIL" --no-allow-unauthenticated \
  --memory 1Gi --cpu 1 --timeout 300 --max-instances 1 --concurrency 20 \
  --set-env-vars=GOOGLE_CLOUD_PROJECT=$PROJECT_ID,GOOGLE_CLOUD_LOCATION=$REGION,GOOGLE_GENAI_USE_VERTEXAI=TRUE,AIDEA_LLM_MODE=vertex,PPT_RENDER_MODE=http,PPT_SERVICE_URL=$PPT_URL,AIDEA_FILE_DELIVERY=inline

export AGENT_URL=$(gcloud run services describe $AGENT_SVC --project "$PROJECT_ID" --region "$REGION" --format='value(status.url)')
gcloud run services update $AGENT_SVC --project "$PROJECT_ID" --region "$REGION" --update-env-vars=AGENT_URL=$AGENT_URL

gcloud run services add-iam-policy-binding $AGENT_SVC --project "$PROJECT_ID" --region "$REGION" \
  --member="serviceAccount:service-$GE_PROJECT_NUMBER@gcp-sa-discoveryengine.iam.gserviceaccount.com" \
  --role="roles/run.invoker"
cd ..
```

客户明确指定了型号时，把 `,MODEL=<该型号>` 加进上面的 `--set-env-vars`。没有指定就不要加，也不要写成另一个固定型号。已经部署过、环境变量里仍带着固定 `MODEL` 的服务，用上面这条命令重新部署一次，这个变量才会去掉。

不要在注册前 curl `/.well-known/agent-card.json`，也不要为了这次探测给部署者补 `run.invoker`。卡片地址在下一节用本次 `$AGENT_URL` 本地生成并核对。

## 5. 生成 Agent Card 并注册到客户 GE

卡片必须由本次 `$AGENT_URL` 生成。`agent-card.template.json` 和 `deploy/agent_card.example.json` 里的 `https://CUSTOMER_CLOUD_RUN_URL` 只是形状，不能拿去注册。

```bash
python3 deploy/make_agent_card.py "$AGENT_URL" > /tmp/aidea-agent-card.json
python3 -c 'import json,sys; card=json.load(open("/tmp/aidea-agent-card.json")); url=sys.argv[1]; assert card["url"]==url, (card["url"], url)' "$AGENT_URL"
CARD=$(python3 -c 'import json; print(json.dumps(json.dumps(json.load(open("/tmp/aidea-agent-card.json")), ensure_ascii=False)))')

curl -X POST \
  -H "Authorization: Bearer $(gcloud auth print-access-token)" \
  -H "X-Goog-User-Project: $GE_PROJECT_ID" \
  -H "Content-Type: application/json" \
  "https://discoveryengine.googleapis.com/v1alpha/projects/$GE_PROJECT_NUMBER/locations/$GE_LOCATION/collections/default_collection/engines/$GE_ENGINE_ID/assistants/default_assistant/agents" \
  -d "{\"displayName\":\"AI化营销场景识别 · 互动版\",\"description\":\"官网诊断、自由文本补充、Top 3 与原因、可选方案/PPT\",\"sharingConfig\":{\"scope\":\"ALL_USERS\"},\"a2aAgentDefinition\":{\"jsonAgentCard\":$CARD}}"
```

读回该 Agent，确认 `sharingConfig.scope` 为 `ALL_USERS`。创建结果仍是 `PRIVATE` 或其他值时再改一次：

```bash
export AGENT_ID=<注册返回的 agent id>
curl -X PATCH \
  -H "Authorization: Bearer $(gcloud auth print-access-token)" \
  -H "X-Goog-User-Project: $GE_PROJECT_ID" \
  -H "Content-Type: application/json" \
  "https://discoveryengine.googleapis.com/v1alpha/projects/$GE_PROJECT_NUMBER/locations/$GE_LOCATION/collections/default_collection/engines/$GE_ENGINE_ID/assistants/default_assistant/agents/$AGENT_ID?updateMask=sharingConfig" \
  -d '{"sharingConfig":{"scope":"ALL_USERS"}}'
```

同名智能体已存在时，更新它的 Agent Card 和 `sharingConfig`，不要再建一个指向别的后端的副本。注销用 `DELETE` 同一资源路径。注册前再核对 `GE_ENGINE_ID`，避免改到别的应用。

打开链接用客户日常 GE 门户里这个智能体的地址。接口只返回资源名时，把门户链接交给客户打开。

## 6. 交付

部署和注册做完就停。不要运行 `pytest` 或 `agent/tests` 里的单元测试，不要做对话冒烟，不要检查自由文本能否进入 Top 3 或「为什么」，不要检查卡片或 PPT，也不要反复验证。

记下实际项目、区域、两个服务 URL、卡片 `url`、GE Engine、Agent ID，以及 `sharingConfig.scope`。打不开门户时，把客户日常 GE 里这个智能体的打开链接交回去。

部署或注册命令失败时，看这条命令的报错并修这一步。不要改去跑对话、Top 3、卡片或 PPT，也不要为了确认 Gemini 型号去调用模型或改写 `MODEL`，也不要另开一轮验证。没有执行过的检查不要写成通过。教学环境的记录不能写成这次客户环境的结果。

PPT 渲染服务没有部署成功时，写入剩余事项，不要写成可用。

## 7. 文件下载（可选兜底）

默认 `AIDEA_FILE_DELIVERY=inline`：PPTX 放在 A2A FilePart 里。这次安装不检查 GE 是否把它显示成可下载文件。

需要签名 URL 时设 `signed_url` 或 `both`。桶保持私有，不要设公开访问。

```bash
gcloud storage buckets create gs://$AIDEA_GCS_BUCKET --project "$PROJECT_ID" --location "$REGION" \
  --uniform-bucket-level-access --public-access-prevention
cat > /tmp/lifecycle.json <<'J'
{"rule":[{"action":{"type":"Delete"},"condition":{"age":1}}]}
J
gcloud storage buckets update gs://$AIDEA_GCS_BUCKET --lifecycle-file=/tmp/lifecycle.json
gcloud storage buckets add-iam-policy-binding gs://$AIDEA_GCS_BUCKET \
  --member="serviceAccount:$AGENT_SA_EMAIL" --role="roles/storage.objectUser"
gcloud iam service-accounts add-iam-policy-binding "$AGENT_SA_EMAIL" --project "$PROJECT_ID" \
  --member="serviceAccount:$AGENT_SA_EMAIL" --role="roles/iam.serviceAccountTokenCreator"
gcloud run services update $AGENT_SVC --project "$PROJECT_ID" --region "$REGION" \
  --update-env-vars=AIDEA_FILE_DELIVERY=both,AIDEA_GCS_BUCKET=$AIDEA_GCS_BUCKET
```

签名 URL 在有效期内拿到链接的人都能下载。对象按上面的生命周期在 1 天后删除。

## 8. 费用

Vertex Gemini、Google Search grounding、Cloud Run、Cloud Build、Artifact Registry、GCS 都按客户项目的用量计费。价格以官方定价页为准。

## 官方文档

- 用 Cloud Run 托管 agent：https://docs.cloud.google.com/gemini/enterprise/docs/a2ui-agents/tutorial-host-agent-cloud-run
- 注册与管理 A2A agent：https://docs.cloud.google.com/gemini/enterprise/docs/register-and-manage-an-a2a-agent
- A2UI 组件参考：https://docs.cloud.google.com/gemini/enterprise/docs/a2ui-agents/a2ui-component-gallery-reference
- Vertex 定价：https://cloud.google.com/vertex-ai/generative-ai/pricing
- Cloud Run 定价：https://cloud.google.com/run/pricing
