extension microsoftGraphV1

param location string
param gatewayName string
param gatewayPrincipalId string
param projectPrincipalId string
param principalId string
@allowed(['User', 'ServicePrincipal'])
param principalType string
@secure()
param applicationInsightsConnectionString string

var suffix = uniqueString(resourceGroup().id)
var functionAppName = 'func-course-${suffix}'
var apiAudience = 'api://${tenant().tenantId}/${functionAppName}'
var toolServerName = 'course-info'
var openApiContract = loadJsonContent('../functions/course-info/openapi.json')
var toolName = openApiContract.paths['/course-info'].get.operationId
var gatewayToolsUserRole = subscriptionResourceId('Microsoft.Authorization/roleDefinitions', 'dce03f8d-857f-4e40-a90d-67770fa6ecd2')

resource apiApplication 'Microsoft.Graph/applications@v1.0' = {
  uniqueName: guid(resourceGroup().id, 'course-info-api')
  displayName: functionAppName
  description: 'Static course information API called only by the AI Gateway managed identity.'
  signInAudience: 'AzureADMyOrg'
  identifierUris: [
    apiAudience
  ]
  api: {
    requestedAccessTokenVersion: 2
  }
}

resource apiServicePrincipal 'Microsoft.Graph/servicePrincipals@v1.0' = {
  appId: apiApplication.appId
}

resource storage 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  name: 'stcourse${suffix}'
  location: location
  kind: 'StorageV2'
  sku: {
    name: 'Standard_LRS'
  }
  properties: {
    minimumTlsVersion: 'TLS1_2'
    supportsHttpsTrafficOnly: true
    allowBlobPublicAccess: false
    allowSharedKeyAccess: false
    publicNetworkAccess: 'Enabled'
  }
}

resource blobService 'Microsoft.Storage/storageAccounts/blobServices@2023-05-01' = {
  parent: storage
  name: 'default'
}

resource deploymentContainer 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: blobService
  name: 'function-packages'
  properties: {
    publicAccess: 'None'
  }
}

resource plan 'Microsoft.Web/serverfarms@2024-11-01' = {
  name: 'plan-course-${suffix}'
  location: location
  kind: 'functionapp'
  sku: {
    name: 'FC1'
    tier: 'FlexConsumption'
  }
  properties: {
    reserved: true
  }
}

resource functionApp 'Microsoft.Web/sites@2024-11-01' = {
  name: functionAppName
  location: location
  kind: 'functionapp,linux'
  tags: {
    'azd-service-name': 'course-info'
  }
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    serverFarmId: plan.id
    httpsOnly: true
    functionAppConfig: {
      deployment: {
        storage: {
          type: 'blobContainer'
          value: '${storage.properties.primaryEndpoints.blob}${deploymentContainer.name}'
          authentication: {
            type: 'SystemAssignedIdentity'
          }
        }
      }
      runtime: {
        name: 'node'
        version: '22'
      }
      scaleAndConcurrency: {
        maximumInstanceCount: 40
        instanceMemoryMB: 2048
      }
    }
    siteConfig: {
      minTlsVersion: '1.2'
      ftpsState: 'Disabled'
      appSettings: [
        {
          name: 'AzureWebJobsStorage__accountName'
          value: storage.name
        }
        {
          name: 'AzureWebJobsStorage__credential'
          value: 'managedidentity'
        }
        {
          name: 'APPLICATIONINSIGHTS_CONNECTION_STRING'
          value: applicationInsightsConnectionString
        }
      ]
    }
  }
}

resource functionStorageOwner 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(storage.id, functionApp.id, 'blob-data-owner')
  scope: storage
  properties: {
    principalId: functionApp.identity.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', 'b7e6dc6d-f1e8-4753-8033-0f276bb0955b')
  }
}

resource authentication 'Microsoft.Web/sites/config@2024-11-01' = {
  parent: functionApp
  name: 'authsettingsV2'
  properties: {
    platform: {
      enabled: true
    }
    globalValidation: {
      requireAuthentication: true
      unauthenticatedClientAction: 'Return401'
    }
    httpSettings: {
      requireHttps: true
    }
    identityProviders: {
      azureActiveDirectory: {
        enabled: true
        registration: {
          clientId: apiApplication.appId
          openIdIssuer: '${environment().authentication.loginEndpoint}${tenant().tenantId}/v2.0'
        }
        validation: {
          allowedAudiences: [
            apiApplication.appId
            apiAudience
          ]
          defaultAuthorizationPolicy: {
            allowedPrincipals: {
              identities: [
                gatewayPrincipalId
              ]
            }
          }
        }
      }
    }
    login: {
      tokenStore: {
        enabled: false
      }
    }
  }
}

#disable-next-line BCP081
resource gateway 'Microsoft.ApiManagement/aigateways@2026-11-01' existing = {
  name: gatewayName
}

#disable-next-line BCP081
resource workspace 'Microsoft.ApiManagement/aigateways/workspaces@2026-11-01' existing = {
  parent: gateway
  name: 'default'
}

var openApiDocument = union(openApiContract, {
  servers: [
    {
      url: 'https://${functionApp.properties.defaultHostName}/api'
    }
  ]
})

#disable-next-line BCP081
resource toolServer 'Microsoft.ApiManagement/aigateways/workspaces/toolServers@2026-11-01' = {
  parent: workspace
  name: toolServerName
  dependsOn: [
    apiServicePrincipal
    authentication
  ]
  properties: {
    toolServerType: 'mcp'
    displayName: 'Algebra 2 course information'
    description: 'Read-only static course data from an Entra-protected Azure Function.'
    allowList: [
      toolName
    ]
    endpoints: [
      {
        id: 'course-info-api'
        kind: 'openApi'
        mode: 'failClosed'
        tools: [
          toolName
        ]
        authentication: {
          managedIdentity: {
            resource: apiAudience
          }
        }
        openApi: {
          specSource: {
            type: 'inline'
            contentBase64: base64(string(openApiDocument))
          }
        }
      }
    ]
  }
}

resource developerToolsUser 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(toolServer.id, principalId, gatewayToolsUserRole)
  scope: toolServer
  properties: {
    principalId: principalId
    principalType: principalType
    roleDefinitionId: gatewayToolsUserRole
  }
}

resource projectToolsUser 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(toolServer.id, projectPrincipalId, gatewayToolsUserRole)
  scope: toolServer
  properties: {
    principalId: projectPrincipalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: gatewayToolsUserRole
  }
}

output mcpEndpoint string = 'https://${gateway.properties.frontend.defaultHostname}/default/toolservers/${toolServerName}/mcp'
output functionEndpoint string = 'https://${functionApp.properties.defaultHostName}/api/course-info'
output apiClientId string = apiApplication.appId
