from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db_session
from app.schemas.expense import ExpenseCreate, ExpenseRead, ExpenseUpdate
from app.services.expense_service import ExpenseService

router = APIRouter(prefix="/expenses", tags=["expenses"])


@router.get("", response_model=list[ExpenseRead])
def list_expenses(
    start: date | None = None,
    end: date | None = None,
    category_id: int | None = None,
    item_id: int | None = None,
    db: Session = Depends(get_db_session),
):
    return ExpenseService(db).list(start=start, end=end, category_id=category_id, item_id=item_id)


@router.post("", response_model=ExpenseRead, status_code=201)
def create_expense(data: ExpenseCreate, db: Session = Depends(get_db_session)):
    return ExpenseService(db).create(data)


@router.get("/{expense_id}", response_model=ExpenseRead)
def get_expense(expense_id: int, db: Session = Depends(get_db_session)):
    row = ExpenseService(db).get(expense_id)
    if not row:
        raise HTTPException(404, "Expense not found")
    return row


@router.patch("/{expense_id}", response_model=ExpenseRead)
def update_expense(expense_id: int, data: ExpenseUpdate, db: Session = Depends(get_db_session)):
    row = ExpenseService(db).update(expense_id, data)
    if not row:
        raise HTTPException(404, "Expense not found")
    return row


@router.delete("/{expense_id}", status_code=204)
def delete_expense(expense_id: int, db: Session = Depends(get_db_session)):
    if not ExpenseService(db).delete(expense_id):
        raise HTTPException(404, "Expense not found")
