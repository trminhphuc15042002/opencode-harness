#!/usr/bin/env node

import apiClient from '@hcengineering/api-client'
import coreModule from '@hcengineering/core'
import taskModule from '@hcengineering/task'
import trackerModule from '@hcengineering/tracker'
import WebSocket from 'ws'

const { connect, markdown } = apiClient
const core = coreModule.default
const taskExports = taskModule
const trackerExports = trackerModule
const task = taskExports.default
const tracker = trackerExports.default
const IssuePriority = trackerExports.IssuePriority

const baseUrl = (process.env.HULY_BASE_URL ?? 'https://huly.nexoratechno.com').replace(/\/$/, '')
const workspace = process.env.HULY_WORKSPACE ?? 'nexoratechnology'
const [command, ...rawArgs] = process.argv.slice(2)

function fail(message) {
  console.error(message)
  process.exitCode = 1
}

function argsToObject(args) {
  const result = { _: [] }
  for (let index = 0; index < args.length; index += 1) {
    const value = args[index]
    if (!value.startsWith('--')) {
      result._.push(value)
      continue
    }
    const key = value.slice(2)
    const next = args[index + 1]
    if (next === undefined || next.startsWith('--')) result[key] = true
    else {
      result[key] = next
      index += 1
    }
  }
  return result
}

async function accountRpc(method, params = {}, token) {
  const response = await fetch(`${baseUrl}/_accounts`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(token === undefined ? {} : { Authorization: `Bearer ${token}` })
    },
    body: JSON.stringify({ method, params })
  })
  const payload = await response.json()
  if (!response.ok || payload.error !== undefined) {
    throw new Error(payload.error?.message ?? payload.error ?? `Huly RPC failed (${response.status})`)
  }
  return payload.result
}

async function getAccountToken() {
  const pat = process.env.HULY_PAT
  if (!pat) throw new Error('Missing HULY_PAT. Configure it in runtime secret storage.')
  const login = await accountRpc('getLoginInfoByPersonalToken', { token: pat })
  if (!login?.token) throw new Error('Huly PAT exchange returned no JWT')
  return login.token
}

async function withClient(callback) {
  const token = await getAccountToken()
  const client = await connect(baseUrl, {
    token,
    workspace,
    socketFactory: (url) => new WebSocket(url)
  })
  try {
    return await callback(client)
  } finally {
    await client.close()
  }
}

function projectView(project) {
  return {
    id: project._id,
    identifier: project.identifier,
    name: project.name,
    description: project.description,
    archived: project.archived,
    private: project.private,
    sequence: project.sequence,
    type: project.type
  }
}

function ticketView(issue) {
  return {
    id: issue._id,
    identifier: issue.identifier,
    title: issue.title,
    description: issue.description,
    projectId: issue.space,
    status: issue.status,
    priority: issue.priority,
    assignee: issue.assignee,
    component: issue.component,
    milestone: issue.milestone,
    dueDate: issue.dueDate,
    attachedTo: issue.attachedTo,
    attachedToClass: issue.attachedToClass,
    collection: issue.collection,
    kind: issue.kind,
    rank: issue.rank,
    parents: issue.parents,
    comments: issue.comments,
    subIssues: issue.subIssues,
    reports: issue.reports,
    estimation: issue.estimation,
    reportedTime: issue.reportedTime,
    remainingTime: issue.remainingTime,
    modifiedOn: issue.modifiedOn,
    createdOn: issue.createdOn
  }
}

async function ticketDetail(client, issue) {
  const view = ticketView(issue)
  if (typeof issue.description === 'string' && issue.description !== '') {
    try {
      view.description = await client.fetchMarkup(
        tracker.class.Issue,
        issue._id,
        'description',
        issue.description,
        'markdown'
      )
    } catch {
      view.descriptionRef = issue.description
      view.description = null
    }
  }
  return view
}

function print(value) {
  console.log(JSON.stringify(value, null, 2))
}

function requireConfirm(args, action) {
  if (args.confirm !== true) {
    throw new Error(`${action} mutates Huly. Review the requested fields, then repeat with --confirm.`)
  }
}

async function resolveProject(client, value) {
  if (!value) throw new Error('Missing --project <identifier-or-id>')
  const project =
    (await client.findOne(tracker.class.Project, { _id: value })) ??
    (await client.findOne(tracker.class.Project, { identifier: value }))
  if (!project) throw new Error(`Project not found: ${value}`)
  return project
}

async function resolveTicket(client, value) {
  if (!value) throw new Error('Missing ticket identifier or id')
  const issue =
    (await client.findOne(tracker.class.Issue, { _id: value })) ??
    (await client.findOne(tracker.class.Issue, { identifier: value }))
  if (!issue) throw new Error(`Ticket not found: ${value}`)
  return issue
}

const commands = {
  async workspaces() {
    const token = await getAccountToken()
    const workspaces = await accountRpc('getUserWorkspaces', {}, token)
    print(workspaces.map(({ url, name, workspaceName, mode, role }) => ({ url, name, workspaceName, mode, role })))
  },

  async projects(args) {
    await withClient(async (client) => {
      const query = args.archived === true ? {} : { archived: { $ne: true } }
      const projects = await client.findAll(tracker.class.Project, query, { sort: { name: 1 } })
      print(projects.map(projectView))
    })
  },

  async 'project-context'(args) {
    await withClient(async (client) => {
      const project = await resolveProject(client, args._[0])
      const taskTypes = await client.findAll(task.class.TaskType, {
        parent: project.type,
        ofClass: tracker.class.Issue
      })
      print({
        project: projectView(project),
        defaultIssueStatus: project.defaultIssueStatus,
        taskTypes: taskTypes.map((item) => ({
          id: item._id,
          name: item.name,
          parent: item.parent,
          ofClass: item.ofClass,
          statuses: item.statuses
        }))
      })
    })
  },

  async tickets(args) {
    await withClient(async (client) => {
      const query = {}
      if (args.project) query.space = (await resolveProject(client, args.project))._id
      if (args.status) query.status = args.status
      const limit = Number.parseInt(args.limit ?? '50', 10)
      const issues = await client.findAll(tracker.class.Issue, query, {
        sort: { modifiedOn: -1 },
        limit: Number.isFinite(limit) ? limit : 50
      })
      print(issues.map(ticketView))
    })
  },

  async ticket(args) {
    await withClient(async (client) => {
      const issue = await resolveTicket(client, args._[0])
      print(await ticketDetail(client, issue))
    })
  },

  async 'create-ticket'(args) {
    requireConfirm(args, 'create-ticket')
    if (!args.title) throw new Error('Missing --title')
    await withClient(async (client) => {
      const project = await resolveProject(client, args.project)
      const issueType = await client.findOne(task.class.TaskType, {
        parent: project.type,
        ofClass: tracker.class.Issue
      })
      if (!issueType) throw new Error(`No issue task type found for project: ${project.identifier}`)
      const statuses = await client.findAll(tracker.class.IssueStatus, { ofAttribute: tracker.attribute.IssueStatus })
      const status = args.status
        ? statuses.find((item) => item._id === args.status || item.name === args.status)
        : statuses.find((item) => item._id === tracker.status.Backlog) ?? statuses[0]
      if (!status) throw new Error('No issue status found for this workspace')

      const last = await client.findOne(tracker.class.Issue, { space: project._id }, { sort: { rank: -1 } })
      const sequenceResult = await client.updateDoc(
        tracker.class.Project,
        core.space.Space,
        project._id,
        { $inc: { sequence: 1 } },
        true
      )
      const number = sequenceResult.object.sequence
      const id = await client.addCollection(
        tracker.class.Issue,
        project._id,
        tracker.ids.NoParent,
        tracker.class.Issue,
        'subIssues',
        {
        title: args.title,
        description: markdown(args.description ?? ''),
        status: status._id,
        priority: IssuePriority[args.priority] ?? IssuePriority.NoPriority,
        assignee: null,
        component: null,
        milestone: null,
        number,
        identifier: `${project.identifier}-${number}`,
        rank: taskExports.makeRank(last?.rank, undefined),
        kind: issueType._id,
        comments: 0,
        subIssues: 0,
        dueDate: null,
        parents: [],
        reportedTime: 0,
        remainingTime: 0,
        estimation: 0,
        reports: 0,
        relations: [],
        childInfo: []
        }
      )
      print(await ticketDetail(client, await client.findOne(tracker.class.Issue, { _id: id })))
    })
  },

  async 'update-ticket'(args) {
    requireConfirm(args, 'update-ticket')
    await withClient(async (client) => {
      const issue = await resolveTicket(client, args._[0])
      const update = {}
      if (args.title) update.title = args.title
      if (args.description !== undefined) {
        // Existing collaborative descriptions must be updated in place. Upload via
        // a temporary document to convert Markdown, then copy its raw markup.
        const tempAttr = `description-${Date.now()}`
        const tempRef = await client.uploadMarkup(
          tracker.class.Issue,
          issue._id,
          tempAttr,
          args.description,
          'markdown'
        )
        const markup = await client.fetchMarkup(
          tracker.class.Issue,
          issue._id,
          tempAttr,
          tempRef,
          'markup'
        )
        await client.markup.collaborator.updateMarkup(
          {
            objectClass: tracker.class.Issue,
            objectId: issue._id,
            objectAttr: 'description'
          },
          markup
        )
      }
      if (args.priority) {
        if (IssuePriority[args.priority] === undefined) throw new Error('Priority must be NoPriority, Urgent, High, Medium, or Low')
        update.priority = IssuePriority[args.priority]
      }
      if (args.kind) update.kind = args.kind
      if (args.status) {
        const status =
          (await client.findOne(tracker.class.IssueStatus, { _id: args.status })) ??
          (await client.findOne(tracker.class.IssueStatus, { name: args.status }))
        if (!status) throw new Error(`Status not found: ${args.status}`)
        update.status = status._id
      }
      if (Object.keys(update).length > 0) {
        await client.updateDoc(tracker.class.Issue, issue.space, issue._id, update)
      } else if (args.description === undefined) {
        throw new Error('No supported update field supplied')
      }
      print(await ticketDetail(client, await client.findOne(tracker.class.Issue, { _id: issue._id })))
    })
  },

  async 'create-project'(args) {
    requireConfirm(args, 'create-project')
    if (!args.name || !args.identifier) throw new Error('Missing --name or --identifier')
    await withClient(async (client) => {
      const template = (await client.findAll(tracker.class.Project, { archived: { $ne: true } }, { limit: 1 }))[0]
      if (!template) throw new Error('No existing project available to determine the workspace project type')
      const identifier = args.identifier.toUpperCase()
      if (await client.findOne(tracker.class.Project, { identifier })) throw new Error(`Project identifier already exists: ${identifier}`)
      const id = await client.createDoc(tracker.class.Project, core.space.Space, {
        name: args.name,
        description: args.description ?? '',
        identifier,
        private: args.private === true,
        archived: false,
        members: [],
        owners: [],
        autoJoin: args.private !== true,
        sequence: 0,
        type: template.type,
        defaultIssueStatus: template.defaultIssueStatus,
        defaultTimeReportDay: template.defaultTimeReportDay
      })
      print(projectView(await client.findOne(tracker.class.Project, { _id: id })))
    })
  }
}

const help = `Usage: node scripts/huly.mjs <command> [options]

Read commands:
  workspaces
  projects [--archived]
  project-context <PROJECT_IDENTIFIER_OR_ID>
  tickets [--project ID] [--status STATUS_ID] [--limit 50]
  ticket <IDENTIFIER_OR_ID>

Write commands (require --confirm):
  create-ticket --project ID --title TEXT [--description TEXT] [--priority High] [--status STATUS] --confirm
  update-ticket <ID> [--title TEXT] [--description TEXT] [--priority High] [--status STATUS] [--kind TASK_TYPE_ID] --confirm
  create-project --name TEXT --identifier KEY [--description TEXT] [--private] --confirm`

try {
  if (!command || command === 'help' || command === '--help') console.log(help)
  else if (!commands[command]) throw new Error(`Unknown command: ${command}\n\n${help}`)
  else await commands[command](argsToObject(rawArgs))
} catch (error) {
  fail(error instanceof Error ? error.message : String(error))
}
