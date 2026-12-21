variable "subscription_id" {
  description = "Azure subscription id (supply via TF_VAR_subscription_id; never commit)."
  type        = string
  default     = "00000000-0000-0000-0000-000000000000"
}

variable "project" {
  type    = string
  default = "liquor"
}

variable "environment" {
  type    = string
  default = "dev"
}

variable "location" {
  type    = string
  default = "australiaeast"
}

variable "monthly_budget_aud" {
  description = "Budget alert threshold for the resource group."
  type        = number
  default     = 5
}

variable "budget_start_date" {
  description = "First day of a month, RFC3339 (e.g. 2027-01-01T00:00:00Z)."
  type        = string
  default     = "2027-01-01T00:00:00Z"
}

variable "alert_emails" {
  type    = list(string)
  default = ["owner@example.invalid"]
}
