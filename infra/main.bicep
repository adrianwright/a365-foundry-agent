targetScope = 'subscription'

@minLength(1)
@maxLength(32)
param environmentName string
param location string
@description('Optional Function hosting region; empty uses the main deployment region.')
param functionLocation string = ''
@description('Object ID of the developer or service principal that will run the scripts.')
param principalId string
@allowed(['User', 'ServicePrincipal'])
param principalType string = 'User'
param modelName string = 'gpt-5.6-luna'
param modelVersion string = '2026-07-09'
param modelCapacity int = 10
@description('Existing project Application Insights connection name to update; empty uses the component name.')
param applicationInsightsConnectionName string = ''

resource resourceGroup 'Microsoft.Resources/resourceGroups@2024-03-01' = {
  name: 'rg-${environmentName}'
  location: location
  tags: {
    'azd-env-name': environmentName
  }
}

module resources './resources.bicep' = {
  name: 'foundry-resources'
  scope: resourceGroup
  params: {
    location: location
    functionLocation: empty(functionLocation) ? location : functionLocation
    principalId: principalId
    principalType: principalType
    modelName: modelName
    modelVersion: modelVersion
    modelCapacity: modelCapacity
    applicationInsightsConnectionName: applicationInsightsConnectionName
  }
}

output AZURE_RESOURCE_GROUP string = resourceGroup.name
output AZURE_SEARCH_ENDPOINT string = resources.outputs.searchEndpoint
output AZURE_AI_PROJECT_ENDPOINT string = resources.outputs.projectEndpoint
output AZURE_AI_MODEL_DEPLOYMENT_NAME string = resources.outputs.modelDeploymentName
output AZURE_AI_AGENT_MODEL string = resources.outputs.agentModel
output AZURE_KNOWLEDGE_BASE_NAME string = 'algebra2'
output AZURE_SEARCH_INDEX_NAME string = 'algebra2-lessons'
output AZURE_KNOWLEDGE_SOURCE_NAME string = 'algebra2-curriculum'
output AZURE_AI_AGENT_NAME string = 'algebra2-tutor'
output AZURE_AI_PROJECT_RESOURCE_ID string = resources.outputs.projectResourceId
output APPLICATIONINSIGHTS_RESOURCE_ID string = resources.outputs.applicationInsightsResourceId
output APPLICATIONINSIGHTS_CONNECTION_STRING string = resources.outputs.applicationInsightsConnectionString
output AZURE_AI_GATEWAY_RESOURCE_ID string = resources.outputs.aiGatewayResourceId
output AZURE_AI_GATEWAY_ENDPOINT string = resources.outputs.aiGatewayEndpoint
output AZURE_AI_GATEWAY_MODEL string = resources.outputs.aiGatewayModel
output AZURE_AI_GATEWAY_MCP_ENDPOINT string = resources.outputs.aiGatewayMcpEndpoint
output AZURE_STATIC_DATA_FUNCTION_ENDPOINT string = resources.outputs.staticDataFunctionEndpoint
output AZURE_STATIC_DATA_API_CLIENT_ID string = resources.outputs.staticDataApiClientId
