#!/bin/bash
# QC-Stream-SPC Shell Completion Script
# 使用方法: source shell_completion.sh 或添加到 ~/.bashrc / ~/.zshrc

# Bash completion for qc-stream-spc CLI
_qc_stream_spc_completion() {
    local cur prev opts
    COMPREPLY=()
    cur="${COMP_WORDS[COMP_CWORD]}"
    prev="${COMP_WORDS[COMP_CWORD-1]}"

    # 主命令
    commands="load list-indicators select start-stream status config-show examples
              dryrun batch-dryrun export-alerts export-status tune-params
              web-server help version"

    # 选项
    options="--mode --interval --limit --quiet --output --format --department
             --indicator --help --version"

    # 子命令选项
    case "${prev}" in
        load)
            COMPREPLY=($(compgen -f -X '!*.csv' -- "${cur}"))
            return 0
            ;;
        list-indicators)
            opts="--department -d"
            COMPREPLY=($(compgen -W "${opts}" -- "${cur}"))
            return 0
            ;;
        select)
            # 科室和指标需要动态获取，这里提供通用选项
            opts="--mode --mu0 --sigma"
            COMPREPLY=($(compgen -W "${opts}" -- "${cur}"))
            return 0
            ;;
        start-stream)
            opts="--mode --interval --limit --quiet"
            COMPREPLY=($(compgen -W "${opts}" -- "${cur}"))
            return 0
            ;;
        dryrun|batch-dryrun)
            opts="--output --format"
            COMPREPLY=($(compgen -W "${opts}" -- "${cur}"))
            return 0
            ;;
        config-show)
            opts="--format --format table --format yaml --format json"
            COMPREPLY=($(compgen -W "${opts}" -- "${cur}"))
            return 0
            ;;
        export-alerts|export-status)
            opts="--output"
            COMPREPLY=($(compgen -W "${opts}" -- "${cur}"))
            return 0
            ;;
        tune-params)
            opts="--mode --department --indicator"
            COMPREPLY=($(compgen -W "${opts}" -- "${cur}"))
            return 0
            ;;
        web-server)
            opts="--port"
            COMPREPLY=($(compgen -W "${opts}" -- "${cur}"))
            return 0
            ;;
        --mode)
            COMPREPLY=($(compgen -W "ewma cusum" -- "${cur}"))
            return 0
            ;;
        --format)
            COMPREPLY=($(compgen -W "table yaml json" -- "${cur}"))
            return 0
            ;;
        -d|--department)
            # 动态科室列表需要从CSV获取
            return 0
            ;;
        *)
            ;;
    esac

    # 主命令补全
    if [[ ${cur} == * ]]; then
        COMPREPLY=($(compgen -W "${commands}" -- "${cur}"))
    fi

    return 0
}

# 注册补全函数
complete -F _qc_stream_spc_completion qc-stream-spc
complete -F _qc_stream_spc_completion python
complete -F _qc_stream_spc_completion python3

# Zsh 补全配置（可选）
# autoload -U compinit
# compinit

echo "QC-Stream-SPC shell completion loaded."
echo "可用命令: load, list-indicators, select, start-stream, status, config-show, examples"
echo "其他命令: dryrun, batch-dryrun, export-alerts, export-status, tune-params, web-server"